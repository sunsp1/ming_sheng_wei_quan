"""Celery 任务：框架测试任务 + AI Agent 异步分析任务。

agent_analyze_dispute 为业务任务：用户提交纠纷后异步调用 Agent
（含 RAG 检索），结果写回 user_dispute_record 的 ai_* 字段。
"""
import logging
import time

from celery import shared_task

logger = logging.getLogger(__name__)


@shared_task(name='core.tasks.add')
def add(x, y):
    """最简单的同步验证：加法。"""
    result = x + y
    logger.info('任务 add(%s, %s) = %s', x, y, result)
    return result


@shared_task(name='core.tasks.echo')
def echo(message):
    """打印一条消息，验证参数传递。"""
    logger.info('echo 收到消息: %s', message)
    return f'echo: {message}'


@shared_task(name='core.tasks.sleep_task')
def sleep_task(seconds=3):
    """模拟耗时任务（爬虫/AI/向量化的抽象占位）。

    返回执行时长与结束时间，用于验证 worker 异步执行。
    """
    started = time.time()
    time.sleep(seconds)
    cost = round(time.time() - started, 2)
    logger.info('耗时任务执行完成，耗时 %s 秒', cost)
    return {'task': 'sleep_task', 'sleep_seconds': seconds, 'cost_seconds': cost}


@shared_task(name='core.tasks.agent_analyze_dispute', bind=True, max_retries=2)
def agent_analyze_dispute(self, record_id):
    """异步调用 AI Agent 分析用户纠纷（含 RAG 检索耗时）。

    流程：更新状态 processing → 调用 agent_builder.run_agent →
    回写识别出的纠纷分类 → 写入分析结果/工具轨迹 → 标记 success（status 联动）；
    失败则记入 ai_error 并标记 failed。
    """
    import json

    from django.utils import timezone

    from apps.core.models import UserDisputeRecord
    from agent.agent_builder import run_agent

    try:
        record = UserDisputeRecord.objects.get(id=record_id)
    except UserDisputeRecord.DoesNotExist:
        logger.error('维权记录 %s 不存在，任务终止', record_id)
        return

    record.ai_status = UserDisputeRecord.AIStatus.PROCESSING
    record.status = UserDisputeRecord.Status.PROCESSING
    record.ai_started_at = timezone.now()
    record.save(update_fields=['ai_status', 'status', 'ai_started_at', 'updated_at'])

    try:
        # 把「标题 + 描述」拼成 Agent 输入
        question = record.description or record.title
        if record.title and record.title not in question:
            question = f'{record.title}。{question}'
        output, steps = run_agent(question)

        # 从工具轨迹中提取纠纷识别结果，回写分类（中文显示名）
        category_name = ''
        for name, _, obs in steps:
            if name == 'identify_dispute':
                try:
                    data = json.loads(obs)
                    category_name = data.get('category_name', '') or ''
                except (ValueError, TypeError):
                    pass
                break
        if category_name and category_name != record.category:
            record.category = category_name

        record.ai_result = output
        record.ai_steps = steps
        record.ai_status = UserDisputeRecord.AIStatus.SUCCESS
        # AI 已给出处理方案，业务处理状态联动为「已处理」
        record.status = UserDisputeRecord.Status.RESOLVED
        record.ai_finished_at = timezone.now()
        record.save(update_fields=[
            'category', 'ai_result', 'ai_steps', 'ai_status', 'status',
            'ai_finished_at', 'updated_at',
        ])
        logger.info('记录 %s AI 分析完成，工具调用 %s 次', record_id, len(steps))
    except Exception as exc:  # noqa: BLE001
        logger.exception('记录 %s AI 分析失败: %s', record_id, exc)
        record.ai_error = str(exc)
        record.ai_status = UserDisputeRecord.AIStatus.FAILED
        record.status = UserDisputeRecord.Status.PENDING  # 可重新分析
        record.ai_finished_at = timezone.now()
        record.save(update_fields=[
            'ai_error', 'ai_status', 'status', 'ai_finished_at', 'updated_at',
        ])
        raise self.retry(exc=exc, countdown=5)  # 重试 2 次


@shared_task(name='core.tasks.run_single_tool_task', bind=True, max_retries=1)
def run_single_tool_task(self, record_id, action, message='', doc_type=''):
    """对已有维权记录补充执行单个工具（evidence/document/procedure）。

    直接调用对应 @tool 函数（用户已指定工具，不经过 Agent 循环）；
    上下文复用原分析中 search_mysql_laws / search_rag_documents 的返回，
    避免重新检索且保证法条引用不编造。
    """
    import json

    from django.utils import timezone

    from apps.core.models import UserDisputeRecord
    from agent.tools.dispute_identifier import identify_dispute
    from agent.tools.evidence_organizer import organize_evidence
    from agent.tools.legal_doc_generator import generate_legal_document
    from agent.tools.rights_procedure import generate_procedure

    try:
        record = UserDisputeRecord.objects.get(id=record_id)
    except UserDisputeRecord.DoesNotExist:
        logger.error('维权记录 %s 不存在，补充工具任务终止', record_id)
        return

    try:
        question = record.description or record.title
        if record.title and record.title not in question:
            question = f'{record.title}。{question}'
        if message:
            question = f'{question}。补充信息：{message}'

        # 纠纷分类（识别工具，确定性规则）
        try:
            category = json.loads(
                identify_dispute.invoke({'question': question}))['category']
        except Exception:  # noqa: BLE001
            category = 'other'

        # 复用原分析的法条/案例上下文
        references = []
        for name, _, obs in (record.ai_steps or []):
            if name in ('search_mysql_laws', 'search_rag_documents'):
                references.append(str(obs))
        references_text = '\n'.join(references)

        if action == 'evidence':
            resp = organize_evidence.invoke({
                'dispute_description': question,
                'existing_evidence': message or '',
            })
            key, result = 'evidence', json.loads(resp)
        elif action == 'document':
            resp = generate_legal_document.invoke({
                'doc_type': doc_type,
                'dispute_category': category,
                'dispute_description': question,
                'references': references_text,
            })
            key, result = 'document', json.loads(resp)
        else:  # procedure
            resp = generate_procedure.invoke({
                'dispute_category': category,
                'dispute_description': question,
                'references': references_text,
            })
            key, result = 'procedure', json.loads(resp)

        extra = dict(record.extra_tool_results or {})
        extra[key] = {
            'action': action,
            'doc_type': doc_type,
            'message': message,
            'result': result,
            'finished_at': timezone.now().isoformat(),
        }
        record.extra_tool_results = extra
        record.save(update_fields=['extra_tool_results', 'updated_at'])
        logger.info('记录 %s 补充工具 %s 执行完成', record_id, action)
    except Exception as exc:  # noqa: BLE001
        logger.exception('记录 %s 补充工具 %s 失败: %s', record_id, action, exc)
        extra = dict(record.extra_tool_results or {})
        extra[action] = {
            'action': action, 'doc_type': doc_type, 'message': message,
            'error': str(exc), 'finished_at': timezone.now().isoformat(),
        }
        record.extra_tool_results = extra
        record.save(update_fields=['extra_tool_results', 'updated_at'])
        raise self.retry(exc=exc, countdown=5)  # 重试 1 次
