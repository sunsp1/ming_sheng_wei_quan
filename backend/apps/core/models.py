"""业务核心模型：法律知识库 / 用户表 / 用户维权记录表。

仅定义数据库 Model 层，不包含接口、爬虫、Agent 或 RAG 检索逻辑。
"""
from django.db import models


class LawKnowledge(models.Model):
    """法律知识库表：存放法律法规、维权指南等知识文档。

    文档在后续 RAG 流水线中会被向量化并写入 ChromaDB，
    is_vectorized 字段用于标记该文档是否已送入向量库，避免重复向量化。
    """

    class Category(models.TextChoices):
        LABOR = 'labor', '劳动纠纷'
        CONSUME = 'consume', '消费维权'
        PROPERTY = 'property', '物业服务'
        MARRIAGE = 'marriage', '婚姻家庭'
        TRAFFIC = 'traffic', '交通事故'
        SOCIAL_SECURITY = 'social_security', '社保公积金'
        OTHER = 'other', '其他'

    title = models.CharField('标题', max_length=200, db_index=True)
    category = models.CharField(
        '分类', max_length=20, choices=Category.choices,
        default=Category.OTHER, db_index=True,
    )
    summary = models.TextField('摘要', blank=True, default='')
    content = models.TextField('正文内容')
    keywords = models.CharField(
        '关键词（逗号分隔）', max_length=200, blank=True, default='',
        help_text='用于检索匹配，多个关键词用英文逗号分隔',
    )
    source = models.CharField('来源', max_length=100, blank=True, default='')

    # ---- 结构化字段（爬虫采集） ----
    # 纠纷类型见上方 category 字段
    law_article_no = models.CharField(
        '法条编号', max_length=100, blank=True, default='',
        help_text='如：《中华人民共和国劳动合同法》第四十七条',
    )
    compensation_standard = models.TextField(
        '赔偿标准', blank=True, default='',
        help_text='如：经济补偿每满一年支付一个月工资',
    )

    # 向量库标记字段：文档是否已送入向量库（ChromaDB）
    is_vectorized = models.BooleanField(
        '是否已送入向量库', default=False, db_index=True,
        help_text='True 表示该文档已完成向量化并写入 ChromaDB',
    )
    vectorized_at = models.DateTimeField('向量化时间', null=True, blank=True)

    created_at = models.DateTimeField('创建时间', auto_now_add=True)
    updated_at = models.DateTimeField('更新时间', auto_now=True)

    class Meta:
        db_table = 'law_knowledge'
        verbose_name = '法律知识'
        verbose_name_plural = verbose_name
        ordering = ['-updated_at']

    def __str__(self):
        return self.title


class LawTextFragment(models.Model):
    """法律长文本片段表：保存案例全文、政策原文、裁判说理等大段文本。

    片段用于后续送入 ChromaDB 向量库（本模块不实现向量化，仅产出原始文本
    数据；由后续 RAG 流水线读取 is_vectorized=False 的片段进行向量化）。
    """

    class FragmentType(models.TextChoices):
        CASE_FULL_TEXT = 'case_full_text', '案例全文'
        POLICY_ORIGINAL = 'policy_original', '政策原文'
        JUDGMENT_REASONING = 'judgment_reasoning', '裁判说理'

    law_knowledge = models.ForeignKey(
        LawKnowledge,
        on_delete=models.CASCADE,
        related_name='fragments',
        verbose_name='所属知识文档',
        db_index=True,
    )
    fragment_type = models.CharField(
        '片段类型', max_length=30, choices=FragmentType.choices,
        db_index=True,
    )
    fragment_index = models.PositiveIntegerField('片段顺序', default=0)
    content = models.TextField('文本片段内容')

    # 向量库标记：该片段是否已完成向量化（与 LawKnowledge.is_vectorized 对应）
    is_vectorized = models.BooleanField(
        '是否已向量化', default=False, db_index=True,
        help_text='True 表示该片段已写入 ChromaDB',
    )
    vectorized_at = models.DateTimeField('向量化时间', null=True, blank=True)

    created_at = models.DateTimeField('创建时间', auto_now_add=True)
    updated_at = models.DateTimeField('更新时间', auto_now=True)

    class Meta:
        db_table = 'law_text_fragment'
        verbose_name = '法律文本片段'
        verbose_name_plural = verbose_name
        ordering = ['law_knowledge_id', 'fragment_index']

    def __str__(self):
        return f'{self.law_knowledge_id}-{self.fragment_type}-{self.fragment_index}'


class UserInfo(models.Model):
    """用户信息表：独立普通表，不继承 Django 内置认证用户。

    密码字段存储密文（后续接入认证时使用哈希算法保存）。
    """

    class Gender(models.TextChoices):
        UNKNOWN = 'unknown', '未知'
        MALE = 'male', '男'
        FEMALE = 'female', '女'

    username = models.CharField('用户名', max_length=50, unique=True, db_index=True)
    password = models.CharField('密码（密文）', max_length=128)
    nickname = models.CharField('昵称', max_length=50, blank=True, default='')
    phone = models.CharField(
        '手机号', max_length=20, unique=True, null=True, blank=True,
        db_index=True,
    )
    email = models.EmailField('邮箱', unique=True, null=True, blank=True)
    avatar = models.URLField('头像地址', max_length=255, blank=True, default='')
    gender = models.CharField(
        '性别', max_length=10, choices=Gender.choices, default=Gender.UNKNOWN,
    )
    region = models.CharField('所在地区', max_length=100, blank=True, default='')
    is_active = models.BooleanField('是否启用', default=True, db_index=True)

    created_at = models.DateTimeField('注册时间', auto_now_add=True)
    updated_at = models.DateTimeField('更新时间', auto_now=True)
    last_login_at = models.DateTimeField('最后登录时间', null=True, blank=True)

    class Meta:
        db_table = 'user_info'
        verbose_name = '用户信息'
        verbose_name_plural = verbose_name
        ordering = ['-created_at']

    def __str__(self):
        return self.nickname or self.username

    # ---- DRF/SimpleJWT 兼容：独立表也提供认证所需接口 ----
    @property
    def is_authenticated(self):
        """DRF 权限/限流判断用，UserInfo 实例即视为已认证。"""
        return True

    @property
    def is_anonymous(self):
        return False


class UserDisputeRecord(models.Model):
    """用户维权记录表：记录用户提交的维权事项及处理进度。

    提交后由 Celery 异步调用 AI Agent 分析（含 RAG 检索），
    结果写入 ai_* 字段；业务处理状态见 status 字段。
    """

    class Status(models.TextChoices):
        PENDING = 'pending', '待处理'
        PROCESSING = 'processing', '处理中'
        RESOLVED = 'resolved', '已解决'
        CLOSED = 'closed', '已关闭'

    class AIStatus(models.TextChoices):
        PENDING = 'pending', '待分析'
        PROCESSING = 'processing', '分析中'
        SUCCESS = 'success', '分析完成'
        FAILED = 'failed', '分析失败'

    user = models.ForeignKey(
        UserInfo,
        on_delete=models.CASCADE,
        related_name='dispute_records',
        verbose_name='所属用户',
        db_index=True,
    )
    title = models.CharField('维权事项标题', max_length=200, db_index=True)
    category = models.CharField(
        '维权类别', max_length=50, blank=True, default='', db_index=True,
        help_text='如：欠薪、消费欺诈、物业纠纷等',
    )
    description = models.TextField('维权详情描述', blank=True, default='')
    credentials = models.JSONField(
        '凭证文件', default=list, blank=True,
        help_text='上传凭证文件的相对路径列表（media/ 下）',
    )
    status = models.CharField(
        '处理状态', max_length=20, choices=Status.choices,
        default=Status.PENDING, db_index=True,
    )
    result = models.TextField('处理结果', blank=True, default='')
    resolved_at = models.DateTimeField('结案时间', null=True, blank=True)

    # ---- AI 分析（Agent 异步执行） ----
    ai_status = models.CharField(
        'AI分析状态', max_length=20, choices=AIStatus.choices,
        default=AIStatus.PENDING, db_index=True,
    )
    ai_result = models.TextField('AI分析结果', blank=True, default='')
    ai_steps = models.JSONField(
        '工具调用轨迹', default=list, blank=True,
        help_text='Agent 调用过的工具及观察结果，元素为 [工具名, 参数, 返回]',
    )
    ai_error = models.TextField('AI分析错误', blank=True, default='')
    ai_started_at = models.DateTimeField('AI分析开始时间', null=True, blank=True)
    ai_finished_at = models.DateTimeField('AI分析完成时间', null=True, blank=True)

    # 补充工具执行结果：{evidence: {...}, document: {...}, procedure: {...}}
    # 用户对已完成分析进一步操作（整理证据/起草文书/生成流程）时写入
    extra_tool_results = models.JSONField(
        '补充工具结果', default=dict, blank=True,
        help_text='用户在详情页对已有分析进一步调用工具的返回结果',
    )

    created_at = models.DateTimeField('创建时间', auto_now_add=True)
    updated_at = models.DateTimeField('更新时间', auto_now=True)

    class Meta:
        db_table = 'user_dispute_record'
        verbose_name = '用户维权记录'
        verbose_name_plural = verbose_name
        ordering = ['-created_at']

    def __str__(self):
        return self.title
