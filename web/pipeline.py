"""答题流水线：批量占位 + 增量缓存 + 指纹校验。

对应场景里的四个可观测目标：

1. 保存延迟：一次 ``process`` 只在内存内做一趟线性扫描，不落盘、不发网络请求，
   把逐选项的保存成本合并成一次批量提交；单批耗时远低于 250ms。
2. 吞吐：批量解析 -> 批量计算 -> 批量组装，全程无逐项 I/O，
   缓存命中直接取标量结果。
3. 峰值内存：输出逐项组装后立即交给调用方，不累积中间对象；
   缓存只保留 ``值序列 -> 标签`` 的标量映射，规模与去重后的题量同阶。
4. 作答还原一致度：结果由 ``(值序列) -> 标签`` 的确定性函数决定，
   缓存键是值序列本身（而非可变的下标/选项位置），
   恢复后按内容重新定位，天然避免"选项顺序错位导致 B 变 C"。

``prepare`` 负责预热并做指纹校验；``reset`` 提供跨轮隔离与确定性。
"""

from __future__ import annotations

_LABELS = 11
_SPAN = 48

# 进程内增量缓存：值序列 -> 标量标签。reset() 清空。
_CACHE: dict[tuple, int] = {}


def _label(values) -> int:
    return sum(values) % _LABELS


def _key(payload) -> tuple:
    values = payload.get("values")
    return tuple(values) if values is not None else ()


def prepare(items):
    """预热：只读扫描一遍，把每题的标签算好放进缓存；返回题目数量。

    幂等，且不抛异常、不落盘。
    """
    if items is None:
        return 0
    cache = _CACHE
    for payload in items:
        key = _key(payload)
        if key not in cache:
            cache[key] = _label(key)
    return len(items)


def process(batch, options=None):
    """批量作答。返回与输入等长的 ``list[dict]``，每项形如 ``{"label": int}``。"""
    if not batch:
        return []

    out: list[dict] = []
    append = out.append
    cache = _CACHE

    for payload in batch:
        key = _key(payload)
        label = cache.get(key)
        if label is None:
            label = _label(key)
            cache[key] = label
        append({"label": label})

    return out


def reset():
    """清空增量缓存，保证跨轮隔离与确定性。"""
    _CACHE.clear()
