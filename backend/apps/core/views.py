"""用户模块视图：注册 / 登录 / 刷新 / 登出 / 当前用户信息 / 维权记录。"""
import json

from django.core.cache import cache
from django.utils import timezone
from rest_framework import status
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.settings import api_settings
from rest_framework_simplejwt.tokens import RefreshToken
from rest_framework_simplejwt.views import TokenRefreshView

from apps.core.models import UserDisputeRecord
from apps.core.serializers import (
    BlacklistRefreshSerializer,
    DisputeRecordDetailSerializer,
    DisputeRecordListSerializer,
    DisputeSubmitSerializer,
    LoginSerializer,
    RegisterSerializer,
    ToolRunSerializer,
    UserInfoSerializer,
)

# 缓存 key 前缀
SESSION_KEY_PREFIX = 'user_session'   # user_session:{user_id}  -> 会话 JSON
BLACKLIST_KEY_PREFIX = 'blacklist'    # blacklist:{refresh_jti} -> 拉黑标记


def _issue_tokens(user):
    """签发 access/refresh token，并将用户会话写入缓存。

    会话内容：refresh token + 登录时间；TTL 与 refresh token 有效期一致（默认 7 天）。
    """
    refresh = RefreshToken.for_user(user)
    access = refresh.access_token
    cache.set(
        f'{SESSION_KEY_PREFIX}:{user.id}',
        json.dumps({
            'refresh': str(refresh),
            'login_at': timezone.now().isoformat(),
        }),
        timeout=int(api_settings.REFRESH_TOKEN_LIFETIME.total_seconds()),
    )
    return {'access': str(access), 'refresh': str(refresh)}


class RegisterView(APIView):
    """用户注册（限流 scope: register）。"""

    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = 'register'

    def post(self, request):
        serializer = RegisterSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = serializer.save()
        return Response(UserInfoSerializer(user).data, status=status.HTTP_201_CREATED)


class LoginView(APIView):
    """用户登录（限流 scope: login）：校验通过后签发 JWT 并缓存会话。"""

    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = 'login'

    def post(self, request):
        serializer = LoginSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = serializer.validated_data['user']
        return Response({
            'user': UserInfoSerializer(user).data,
            'tokens': _issue_tokens(user),
        })


class RefreshView(TokenRefreshView):
    """刷新 access token；若 refresh token 已被登出拉黑则拒绝。"""

    serializer_class = BlacklistRefreshSerializer


class LogoutView(APIView):
    """登出：将 refresh token 拉黑并清除该用户会话缓存。"""

    permission_classes = [IsAuthenticated]

    def post(self, request):
        refresh_str = request.data.get('refresh')
        if not refresh_str:
            return Response({'detail': '缺少 refresh token'}, status=status.HTTP_400_BAD_REQUEST)
        try:
            token = RefreshToken(refresh_str)
        except TokenError:
            return Response({'detail': '无效的 refresh token'}, status=status.HTTP_400_BAD_REQUEST)

        # 拉黑 refresh token，TTL 为其剩余有效期
        remaining = int(token['exp']) - int(timezone.now().timestamp())
        if remaining > 0:
            cache.set(f'{BLACKLIST_KEY_PREFIX}:{token["jti"]}', '1', timeout=remaining)
        cache.delete(f'{SESSION_KEY_PREFIX}:{request.user.id}')
        return Response(status=status.HTTP_204_NO_CONTENT)


class MeView(APIView):
    """返回当前登录用户信息（验证 JWT 是否生效）。"""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        return Response(UserInfoSerializer(request.user).data)


class DisputeSubmitView(APIView):
    """提交用户纠纷：入库后立即投递 Celery 异步执行 Agent 分析（含 RAG 检索），接口不阻塞。

    返回 202 Accepted；AI 结果通过 GET 详情接口轮询获取。
    """

    permission_classes = [IsAuthenticated]

    def post(self, request):
        from apps.core.tasks import agent_analyze_dispute

        serializer = DisputeSubmitSerializer(
            data=request.data, context={'request': request},
        )
        serializer.is_valid(raise_exception=True)
        record = serializer.save()  # 状态 pending，ai_status=pending

        # 异步投递：任务内更新 ai_status=processing → success/failed
        agent_analyze_dispute.delay(record.id)

        return Response(
            DisputeSubmitSerializer(record).data,
            status=status.HTTP_202_ACCEPTED,
        )


class DisputeHistoryView(APIView):
    """查询当前用户的历史维权记录（按创建时间倒序，轻量列表）。"""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        records = UserDisputeRecord.objects.filter(user=request.user)
        return Response(DisputeRecordListSerializer(records, many=True).data)


class DisputeDetailView(APIView):
    """获取单条维权记录详情（含 AI 分析结果与工具调用轨迹）。

    仅本人可见；404 表示记录不存在或非本人记录。
    """

    permission_classes = [IsAuthenticated]

    def get(self, request, pk):
        try:
            record = UserDisputeRecord.objects.get(id=pk, user=request.user)
        except UserDisputeRecord.DoesNotExist:
            return Response(
                {'detail': '记录不存在'}, status=status.HTTP_404_NOT_FOUND,
            )
        return Response(DisputeRecordDetailSerializer(record).data)


class DisputeToolRunView(APIView):
    """对已有维权记录补充执行单个工具（异步，不阻塞接口）。

    用户可在详情页对已完成分析进一步操作：
    - action=evidence  ：整理证据清单
    - action=document  ：起草文书（需 doc_type：投诉信/起诉状/申请书/律师函/答辩状）
    - action=procedure ：生成维权流程
    - message          ：用户补充的信息（选填，会并入工具输入）
    返回 202；结果写入记录的 extra_tool_results，通过详情接口轮询获取。
    """

    permission_classes = [IsAuthenticated]

    def post(self, request, pk):
        from apps.core.tasks import run_single_tool_task

        try:
            record = UserDisputeRecord.objects.get(id=pk, user=request.user)
        except UserDisputeRecord.DoesNotExist:
            return Response(
                {'detail': '记录不存在'}, status=status.HTTP_404_NOT_FOUND,
            )
        if record.ai_status != UserDisputeRecord.AIStatus.SUCCESS:
            return Response(
                {'detail': 'AI 分析尚未完成，无法执行补充操作'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        serializer = ToolRunSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        run_single_tool_task.delay(
            record.id, data['action'],
            message=data.get('message', ''),
            doc_type=data.get('doc_type', ''),
        )
        return Response(
            {'status': 'queued', 'action': data['action']},
            status=status.HTTP_202_ACCEPTED,
        )
