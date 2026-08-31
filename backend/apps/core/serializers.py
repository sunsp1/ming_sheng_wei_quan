"""用户模块序列化器：注册 / 登录 / 用户信息 / 黑名单刷新 / 维权记录。"""
import uuid

from django.contrib.auth.hashers import check_password, make_password
from django.core.cache import cache
from rest_framework import serializers
from rest_framework_simplejwt.exceptions import InvalidToken, TokenError
from rest_framework_simplejwt.serializers import TokenRefreshSerializer
from rest_framework_simplejwt.settings import api_settings

from apps.core.models import UserDisputeRecord, UserInfo

# 会话/黑名单缓存 key 前缀（与 views 保持一致）
BLACKLIST_KEY_PREFIX = 'blacklist'


class UserInfoSerializer(serializers.ModelSerializer):
    """用户信息序列化（不含密码等敏感字段）。"""

    class Meta:
        model = UserInfo
        fields = [
            'id', 'username', 'nickname', 'phone', 'email',
            'avatar', 'gender', 'region', 'is_active', 'created_at',
        ]
        read_only_fields = ['id', 'is_active', 'created_at']


class RegisterSerializer(serializers.ModelSerializer):
    """注册：创建 UserInfo，密码存储为哈希密文。"""

    username = serializers.CharField(max_length=50)
    password = serializers.CharField(
        write_only=True, min_length=6, max_length=64,
        error_messages={'min_length': '密码至少 6 位'},
    )
    nickname = serializers.CharField(required=False, allow_blank=True, max_length=50)
    phone = serializers.CharField(required=False, allow_blank=True, allow_null=True, max_length=20)
    email = serializers.EmailField(required=False, allow_blank=True, allow_null=True)

    class Meta:
        model = UserInfo
        fields = ['username', 'password', 'nickname', 'phone', 'email', 'gender', 'region']

    def validate_username(self, value):
        value = value.strip()
        if not value:
            raise serializers.ValidationError('用户名不能为空')
        if UserInfo.objects.filter(username=value).exists():
            raise serializers.ValidationError('用户名已存在')
        return value

    def validate_phone(self, value):
        if value in (None, ''):
            return None
        value = value.strip()
        if UserInfo.objects.filter(phone=value).exists():
            raise serializers.ValidationError('手机号已被注册')
        return value

    def validate_email(self, value):
        if value in (None, ''):
            return None
        value = value.strip()
        if UserInfo.objects.filter(email=value).exists():
            raise serializers.ValidationError('邮箱已被注册')
        return value

    def create(self, validated_data):
        validated_data['password'] = make_password(validated_data['password'])
        return UserInfo.objects.create(**validated_data)


class LoginSerializer(serializers.Serializer):
    """登录校验：用户名 + 密码，校验通过后返回用户实例。"""

    username = serializers.CharField()
    password = serializers.CharField(trim_whitespace=False)

    def validate(self, attrs):
        username = attrs.get('username', '').strip()
        password = attrs.get('password', '')
        try:
            user = UserInfo.objects.get(username=username)
        except UserInfo.DoesNotExist:
            raise serializers.ValidationError({'username': '用户名或密码错误'})
        if not check_password(password, user.password):
            raise serializers.ValidationError({'username': '用户名或密码错误'})
        if not user.is_active:
            raise serializers.ValidationError({'username': '账号已被禁用'})
        attrs['user'] = user
        return attrs


class BlacklistRefreshSerializer(TokenRefreshSerializer):
    """刷新 access token。

    - 先检查 refresh token 是否已被登出拉黑（黑名单存缓存）
    - 不调用 super().validate()：simplejwt 5.5 默认实现会查询 Django auth.User，
      对独立表 UserInfo 不兼容，这里手动签发新 access token。
    """

    def validate(self, attrs):
        try:
            refresh = self.token_class(attrs['refresh'])
        except TokenError as exc:
            raise InvalidToken('无效或过期的 refresh token') from exc
        if cache.get(f'{BLACKLIST_KEY_PREFIX}:{refresh["jti"]}'):
            raise InvalidToken('refresh token 已失效，请重新登录')

        data = {'access': str(refresh.access_token)}
        if api_settings.ROTATE_REFRESH_TOKENS:
            if api_settings.BLACKLIST_AFTER_ROTATION:
                try:
                    refresh.blacklist()
                except AttributeError:
                    # blacklist app 未安装时无该方法
                    pass
            refresh.set_jti()
            refresh.set_exp()
            refresh.set_iat()
            data['refresh'] = str(refresh)
        return data


class DisputeSubmitSerializer(serializers.ModelSerializer):
    """提交用户纠纷：标题/描述 + 凭证文件（multipart），AI 异步分析。

    - files 为 write_only 的文件列表字段，由 multipart 解析
    - 标题留空时自动取描述前 20 字
    - 文件保存至 MEDIA_ROOT/credentials/<记录id>/ 下，相对路径存入 credentials
    """

    title = serializers.CharField(
        required=False, allow_blank=True, max_length=200,
        help_text='选填，留空自动取描述前 20 字',
    )
    files = serializers.ListField(
        child=serializers.FileField(max_length=100,
                                    allow_empty_file=False),
        required=False, write_only=True,
        help_text='凭证文件列表（multipart 字段名 files）',
    )

    class Meta:
        model = UserDisputeRecord
        fields = ['id', 'title', 'description', 'files', 'ai_status', 'created_at']
        read_only_fields = ['id', 'ai_status', 'created_at']

    def validate_title(self, value):
        # 留空允许（由 create 自动生成），仅去除首尾空白
        return (value or '').strip()

    def create(self, validated_data):
        from pathlib import Path

        from django.conf import settings

        files = validated_data.pop('files', [])
        # 标题为空时自动从描述截取
        if not validated_data.get('title'):
            validated_data['title'] = validated_data.get('description', '未命名维权事项')[:20]
        record = UserDisputeRecord.objects.create(
            user=self.context['request'].user, **validated_data,
        )

        # 保存凭证文件
        saved = []
        for f in files:
            ext = Path(f.name).suffix.lower()
            filename = f'{uuid.uuid4().hex}{ext}'
            rel_path = Path('credentials') / str(record.id) / filename
            abs_path = Path(settings.MEDIA_ROOT) / rel_path
            abs_path.parent.mkdir(parents=True, exist_ok=True)
            with abs_path.open('wb') as out:
                for chunk in f.chunks():
                    out.write(chunk)
            saved.append(rel_path.as_posix())
        if saved:
            record.credentials = saved
            record.save(update_fields=['credentials'])
        return record


class DisputeRecordListSerializer(serializers.ModelSerializer):
    """历史维权记录列表（不含 AI 长文本，列表轻量化）。"""

    class Meta:
        model = UserDisputeRecord
        fields = [
            'id', 'title', 'category', 'status', 'ai_status',
            'created_at', 'updated_at',
        ]


class ToolRunSerializer(serializers.Serializer):
    """对已有维权记录补充执行单个工具（整理证据/起草文书/生成流程）。

    - action: evidence=整理证据清单 / document=起草文书 / procedure=生成维权流程
    - message: 用户补充的信息（选填）
    - doc_type: 仅 action=document 时必填（投诉信/起诉状/申请书/律师函/答辩状）
    """

    ACTION_CHOICES = ['evidence', 'document', 'procedure']

    action = serializers.ChoiceField(choices=ACTION_CHOICES)
    message = serializers.CharField(required=False, allow_blank=True, max_length=2000)
    doc_type = serializers.CharField(required=False, allow_blank=True, max_length=20)

    def validate(self, attrs):
        if attrs['action'] == 'document' and not attrs.get('doc_type'):
            raise serializers.ValidationError(
                {'doc_type': '起草文书需选择文书类型（投诉信/起诉状/申请书/律师函/答辩状）'},
            )
        return attrs


class DisputeRecordDetailSerializer(serializers.ModelSerializer):
    """单条维权记录详情（含 AI 分析结果与工具调用轨迹）。"""

    ai_steps = serializers.JSONField(required=False)
    credentials = serializers.JSONField(required=False)
    extra_tool_results = serializers.JSONField(required=False)

    class Meta:
        model = UserDisputeRecord
        fields = [
            'id', 'title', 'category', 'description', 'credentials', 'status',
            'ai_status', 'ai_result', 'ai_steps', 'ai_error', 'extra_tool_results',
            'ai_started_at', 'ai_finished_at', 'created_at', 'updated_at',
        ]
        read_only_fields = fields
