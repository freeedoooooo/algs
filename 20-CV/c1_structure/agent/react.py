"""受限 ReAct 调度器：封闭工具白名单 + 轮次预算 + 确定性终止。

与无界 ReAct 的区别（审计场景必须）：
  1. 工具集是代码注册的封闭集合，LLM 只能从中选，越界直接拒绝；
  2. 终止由确定性验证器判定（达标函数），LLM 说"完成"不算数；
  3. 轮次有硬上限（默认 6），耗尽预算带轨迹交人工；
  4. 每轮工具调用与结果全部留痕，可回放。

LLM 每轮返回结构化决策：{"tool": 工具名, "args": {...}, "thought": 说明}。
编排器执行工具 → 把结果作为 observation 回喂 → 下一轮，直到 done 或预算耗尽。
"""
import json
import logging
import time

from .llm import LLMSchemaFail
from ..logging_config import text_fingerprint

logger = logging.getLogger(__name__)


def _fingerprint(value):
    try:
        text = json.dumps(value, sort_keys=True, ensure_ascii=False,
                          default=str)
    except (TypeError, ValueError):
        text = str(value)
    return text_fingerprint(text)


class ReActBudgetExhausted(Exception):
    """轮次预算耗尽，未能达标。"""


class ReActToolDenied(Exception):
    """LLM 请求了白名单外的工具。"""


class ReActResult:
    def __init__(self, value, done, rounds, trace):
        self.value = value
        self.done = done
        self.rounds = rounds
        self.trace = trace

    def as_dict(self):
        return {'value': self.value, 'done': self.done,
                'rounds': self.rounds, 'trace': self.trace}


class ReActLoop:
    """受限 ReAct 循环。

    tools      : {name: callable(args) -> dict} 封闭白名单
    is_done    : (state, observation) -> bool 确定性达标判定
    llm_fn     : (prompt, state) -> dict 决策函数（可注入，测试用）
    max_rounds : 硬上限
    """

    def __init__(self, tools, is_done, llm_fn, max_rounds=6):
        self.tools = dict(tools or {})
        self.is_done = is_done
        self.llm_fn = llm_fn
        self.max_rounds = max(1, int(max_rounds))
        if not self.tools:
            raise ValueError('ReAct 工具集不能为空')

    def run(self, goal, initial=None):
        started = time.monotonic()
        state = dict(initial or {})
        trace = []
        observation = {'goal': goal, 'state': state}
        logger.info('event=react_start goal_%s tools=%s max_rounds=%s',
                    _fingerprint(goal), ','.join(sorted(self.tools)),
                    self.max_rounds)
        for round_no in range(1, self.max_rounds + 1):
            logger.debug('event=react_decision_start round=%s', round_no)
            decision = self.llm_fn(observation, state)
            if not isinstance(decision, dict):
                logger.error('event=react_decision_failed round=%s error_type=%s',
                             round_no, type(decision).__name__)
                raise LLMSchemaFail('ReAct 决策须为 JSON 对象')
            tool = decision.get('tool')
            args = decision.get('args') or {}
            logger.info('event=react_decision round=%s tool=%s arg_keys=%s thought_%s',
                        round_no, tool,
                        ','.join(sorted(args)) if isinstance(args, dict) else '-',
                        _fingerprint(decision.get('thought')))
            if tool == 'finish':
                done = bool(self.is_done(state, observation))
                trace.append({'round': round_no, 'tool': 'finish',
                              'thought': decision.get('thought'),
                              'done': done})
                if done:
                    logger.info('event=react_complete done=true rounds=%s elapsed_ms=%d',
                                round_no,
                                int((time.monotonic() - started) * 1000))
                    return ReActResult(state.get('result'), True,
                                       round_no, trace)
                logger.warning('event=react_finish_rejected round=%s', round_no)
                observation = {'not_done': '验证器判定未达标，请继续',
                               'state': state}
                continue
            if tool not in self.tools:
                logger.warning('event=react_tool_denied round=%s tool=%s available=%s',
                               round_no, tool, ','.join(sorted(self.tools)))
                raise ReActToolDenied(
                    '工具不在白名单: {}；可用: {}'.format(
                        tool, ', '.join(sorted(self.tools))))
            logger.debug('event=react_tool_start round=%s tool=%s args_%s',
                         round_no, tool, _fingerprint(args))
            tool_started = time.monotonic()
            try:
                result = self.tools[tool](args)
            except Exception as exc:
                logger.error('event=react_tool_failed round=%s tool=%s error_type=%s elapsed_ms=%d',
                             round_no, tool, type(exc).__name__,
                             int((time.monotonic() - tool_started) * 1000))
                raise
            if not isinstance(result, dict):
                logger.error('event=react_tool_failed round=%s tool=%s error_type=%s',
                             round_no, tool, type(result).__name__)
                raise LLMSchemaFail('工具 {} 须返回 dict'.format(tool))
            state.update({k: v for k, v in result.items()
                          if k not in ('round', 'tool')})
            trace.append({'round': round_no, 'tool': tool, 'args': args,
                          'thought': decision.get('thought'),
                          'result': result})
            observation = {'tool': tool, 'observation': result, 'state': state}
            logger.info('event=react_tool_complete round=%s tool=%s result_keys=%s result_%s elapsed_ms=%d',
                        round_no, tool, ','.join(sorted(result)),
                        _fingerprint(result),
                        int((time.monotonic() - tool_started) * 1000))
            if self.is_done(state, observation):
                logger.info('event=react_complete done=true rounds=%s elapsed_ms=%d',
                            round_no,
                            int((time.monotonic() - started) * 1000))
                return ReActResult(state.get('result'), True, round_no, trace)
        logger.warning('event=react_budget_exhausted rounds=%s elapsed_ms=%d',
                       self.max_rounds,
                       int((time.monotonic() - started) * 1000))
        return ReActResult(state.get('result'), False, self.max_rounds, trace)


def render_tools(tools):
    """工具白名单文本（供 prompt 展示）。"""
    lines = []
    for name, fn in sorted((tools or {}).items()):
        doc = (fn.__doc__ or '').strip().split('\n')[0]
        lines.append('- {}: {}'.format(name, doc))
    return '\n'.join(lines)
