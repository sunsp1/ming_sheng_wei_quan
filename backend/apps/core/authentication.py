"""自定义 JWT 认证：将 SimpleJWT 从 Django auth.User 切换到独立表 UserInfo。

UserInfo 是独立普通表（不继承 AbstractUser），通过覆盖 JWTAuthentication.user_model
让 SimpleJWT 校验 access token 时按 UserInfo 主键查询。
"""
from rest_framework_simplejwt.authentication import JWTAuthentication

from apps.core.models import UserInfo


class UserInfoJWTAuthentication(JWTAuthentication):
    """基于 UserInfo 表的 JWT 认证。"""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # 父类 __init__ 会把 user_model 覆盖为 Django auth.User，这里改回独立表 UserInfo
        self.user_model = UserInfo
