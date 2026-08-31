"""标记已向量化的知识记录。

用法：
    python manage.py mark_vectorized --ids 1,2,3

场景：后续 RAG 流水线把 LawKnowledge 及其 LawTextFragment 向量化并写入
ChromaDB 后，调用本命令将其 is_vectorized 置为 True，避免重复向量化。
"""
from django.core.management.base import BaseCommand
from django.utils import timezone

from apps.core.models import LawKnowledge, LawTextFragment


class Command(BaseCommand):
    help = '标记 law_knowledge / law_text_fragment 中已完成向量化的记录'

    def add_arguments(self, parser):
        parser.add_argument(
            '--ids', required=True,
            help='逗号分隔的 LawKnowledge 主键，如：1,2,3',
        )

    def handle(self, *args, **options):
        ids = [int(x.strip()) for x in options['ids'].split(',') if x.strip()]
        if not ids:
            raise CommandError('--ids 不能为空')

        now = timezone.now()
        docs_updated = LawKnowledge.objects.filter(id__in=ids).update(
            is_vectorized=True, vectorized_at=now,
        )
        frags_updated = LawTextFragment.objects.filter(
            law_knowledge_id__in=ids,
        ).update(is_vectorized=True, vectorized_at=now)

        self.stdout.write(self.style.SUCCESS(
            f'已标记文档 {docs_updated} 条、片段 {frags_updated} 条为已向量化'
        ))
