"""排队仿真：几个协助人员，求助随机到来，一个人一次处理一个，处理中不打断。"""
import heapq
import math

import numpy as np


def erlang_c(c, load):
    """c 个人、负荷 load（人）时，来了要等的概率。"""
    top = load ** c / math.factorial(c) * c / (c - load)
    return top / (sum(load ** k / math.factorial(k) for k in range(c)) + top)


def theory_waits(c, rate_urgent, rate_other, handle):
    """平均等待的公式解（分钟）：先到先处理；急的优先时，急的和不急的。处理时长同为指数分布、处理中不打断。"""
    load = (rate_urgent + rate_other) * handle
    w0 = erlang_c(c, load) * handle / c
    r1, r = rate_urgent * handle / c, load / c
    return w0 / (1 - r), w0 / (1 - r1), w0 / ((1 - r1) * (1 - r))


def simulate(c, arrive, handle, prio, delay=None):
    """返回每个求助等了多久（分钟）。prio 小的先处理；delay 是定级晚了多久（这段时间按不急的排）。"""
    n = len(arrive)
    free = [0.0] * c
    heapq.heapify(free)
    low, high, up = [], [], []
    wait = np.full(n, np.nan)
    i = 0
    left = n
    done = np.zeros(n, bool)
    while left:
        t = heapq.heappop(free)
        if not low and not high and i < n and arrive[i] > t:
            t = arrive[i]
        while i < n and arrive[i] <= t:
            if prio[i] == 0 and (delay is None or delay[i] <= 0):
                heapq.heappush(high, (arrive[i], i))
            else:
                heapq.heappush(low, (arrive[i], i))
                if prio[i] == 0:
                    heapq.heappush(up, (arrive[i] + delay[i], i))
            i += 1
        while up and up[0][0] <= t:
            _, j = heapq.heappop(up)
            if not done[j]:
                heapq.heappush(high, (arrive[j], j))
        j = None
        for q in (high, low):
            while q and done[q[0][1]]:
                heapq.heappop(q)
            if q:
                j = heapq.heappop(q)[1]
                break
        if j is None:
            heapq.heappush(free, t)
            continue
        done[j] = True
        wait[j] = t - arrive[j]
        heapq.heappush(free, t + handle[j])
        left -= 1
    return wait


def run(c, rate, urgent_share, handle_mean, miss, false, late_share, late_min, seed, n):
    """rate：每分钟求助数。miss：紧急的被当成不急的比例；false：不急的被当成急的比例；
    late_share：紧急里只有大模型听出来的比例，要晚 late_min 分钟才提上来。miss=None 表示先到先处理。"""
    rng = np.random.default_rng(seed)
    arrive = np.cumsum(rng.exponential(1 / rate, n))
    handle = rng.exponential(handle_mean, n)
    urgent = rng.random(n) < urgent_share
    u, v = rng.random(n), rng.random(n)
    if miss is None:
        prio, delay = np.ones(n, int), None
    else:
        seen = np.where(urgent, u >= miss, v < false)
        prio = np.where(seen, 0, 1)
        delay = np.where(urgent & seen & (u >= 1 - late_share), late_min, 0.0)
    w = simulate(c, arrive, handle, prio, delay)
    k = slice(n // 20, None)  # 去掉开头还没排起队的一段
    return w[k], urgent[k]
