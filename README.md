# 无人出租车运营分析与远程协助求助排队原型

**做了什么**：用加州监管部门公开的无人出租车季度报表，算出乘客等多久、车停在哪、哪些要人帮忙；再做一个能点的求助排队台，把紧急的排到前面。
**得到什么**：在 126 条模型写的求助语句上，只用关键词规则把 12 / 66 条紧急求助当成不急，加上本机大模型后是 1 / 66 条；不急的被当成急，两种做法都是 2 / 60 条。在人手仿真里，紧急求助等得更短，大部分靠写死的规则，大模型只再帮一点。
**最大的局限**：求助语句是另一个模型写的，不是真实乘客说的，场景和规则又出自同一个 AI 助手，成绩会偏好；公开表里没有求助次数和处理时长，人手仿真用了假设；没有接任何车辆，也没有真实协助人员试过。

![求助排队台截图](docs/img/desk.png)

打开[在线网页](https://luoaini1213.github.io/robotaxi-service-ops/)，或者下载后双击 [index.html](index.html)，不需要联网。

## 1. 官方数据里看到什么

来源是[加州公用事业委员会的季度报表](https://www.cpuc.ca.gov/regulatory-services/licensing/transportation-licensing-and-analysis-branch/autonomous-vehicle-programs/quarterly-reporting)。两家运营商的阶段、车队和公开字段都不同，**所以分开看，不比谁好谁坏，也不比谁更安全**。

**运营商 B（Zoox，免费试运营，车上没有安全员，2026-07-01 至 2026-09-30）**

- 看得见结果的 42,692 单已完成订单，从叫车到上车的中位数是 22.3 分钟，28.9% 等了 30 分钟以上。全部等待时间里约 54% 花在派到车之前。这是只对排队名单上的乘客和体验店访客开放的小规模服务（平均每天约 26 辆车），不能当成正式运营的水平。
- 16 时叫车的中位数最长（37.4 分钟），22 时最短（15.3 分钟）。
- 三个月上报 1,551 次“停住 2 分钟以上、没有外面帮助走不了”（这是监管部门的上报口径），合每 100 单 3.6 次。看得见细节的 1,525 次里，74% 占住行车道（官方口径是停在当时不许停车的地方，不等于后面的车过不去），311 次车里有乘客，158 次发生时已经有别的车停着，最多同时停了 9 辆（2026-09-26）。这 1,525 次最后都写着“恢复行驶”，没有一次记录派人到现场。
- 17 时每 100 单停住 8.9 次，21 时是 1.8 次。17 时的停车分散在 70 天里，最多的一天 12 次，不是某一天的事故造成的。报表没写原因。

**运营商 A（Waymo，正式收费运营）**

- 只算正式收费运营那份报表，2026-09 完成 1,528,823 单，49.2% 的里程没有载客；2026-04 是 40.7%。
- 2026Q3 有 4,319,203 次叫车，4.0% 被乘客取消，1.1% 乘客没出现，0.2% 被公司取消。
- 同一季每 10 万单有 27.8 件投诉，前六季在 11.1 到 15.1 之间。报表没说明为什么变多，也可能是归类办法变了，不能直接当成服务变差。
- 地区差别：能看到分区订单的最后一个月是 2024-12，571 个有订单的人口普查小区里，订单最多的一成占了 54% 的上车量。

**看不到的**：运营商 A 的订单时间、停车细节和分区订单（2025 年起）都被遮住；运营商 B 有 18,137 行订单（占 30%）结果被遮住，没等到车的人很可能在里面，所以上面的等待时间不能代表所有叫过车的人。被遮住的内容一律当作没有，不去反推。

## 2. 先做哪个

| 问题 | 要不要用大模型 |
|---|---|
| 车停住、乘客求助，先处理哪个 | **本项目做这个**。听懂没有标准说法的求助，适合用；能不能继续开、要不要报警，不能交给它 |
| 等车久，不知道还要等多久 | 要用公司自己的派车数据做预测，公开表不够，没做 |
| 需要电动轮椅车的人坐不上（两家自有车队都是 0 辆） | 缺的是车，加大模型解决不了 |

依据和影响写在[需求文档](docs/requirements-doc.md)里。

## 3. 排队台怎么分工

- **程序**：按车辆状态和用词定等级，排队，拦下不该说的话。
- **大模型**（本机的 qwen3.5:4b）：听懂乘客的话，只能把等级往急里提，不能往下降。起草回复的功能默认关着，原因见第 4 节。
- **真人**：接手等级 1、2，决定是否报警，确认每一条回复。

## 4. 考试结果

场景和等级最先定好并提交；规则用练习题改过一轮后定稿，定稿时没有看过考试语句。考试语句由另一个没见过规则的模型（gemma3:4b）写，计划 144 条，7 条没写成；AI 助手在大模型答题之前逐条核对有没有把场景说清，剔除 11 条（[名单和原因](config/dropped_messages.csv)），剩 126 条，来自 46 个场景。考试只跑一次，之后没有再改规则。

| 做法 | 紧急的被当成不急 | 其中等级 1 | 不急的被当成急 |
|---|---|---|---|
| 先到先处理 | 不分急缓 | 不分急缓 | 不分急缓 |
| 关键词规则 | 12 / 66（18.2%） | 4 / 34 | 2 / 60（3.3%） |
| 大模型直接定级 | 8 / 66（12.1%） | 0 / 34 | 2 / 60（3.3%） |
| 规则加大模型 | 1 / 66（1.5%） | 0 / 34 | 2 / 60（3.3%） |

- 后三种做法都看得到车辆状态。“关键词规则”包括两部分：车辆状态规则（停在哪、停了多久、有没有碰撞）和词表。
- 规则加大模型的漏判率，95% 的把握在 0.3% 到 8.1% 之间；同一场景有几种说法，不是互相独立的，真实范围更宽。
- 剔除那几条会不会让结果变好看？把写成了但被剔除的也算进去，漏掉的紧急求助是：关键词规则 14 / 70，规则加大模型 1 / 70；误报是关键词规则 3 / 67，规则加大模型 4 / 67，这时加大模型会多误报一条。
- **场景和规则是同一个 AI 助手写的**，场景的类别和大模型要听的情况对得上，这会让结果偏好。真实求助会更杂，上线前必须用真实求助重考。
- **起草回复没过关**：大模型起草了 59 条，程序按禁用说法拦下 0 条；AI 助手逐条看，至少 16 条答非所问或提了做不到的事（[名单](config/draft_review.csv)；只列明显的，标准严一点会更多）。按事先定的标准，排队台默认只用固定话术，草稿只能由人点开、改过再发。
- 大模型听懂一条话，中位数 4.7 秒（4 GB 显存的笔记本，当时还有别的任务在跑）。

关键词规则漏掉的，多是没写进词表的说法，比如“突然没了反应”“车里那位老人家要晕了”。大模型直接定级没有把等级 1 判成不急，但漏了好几条车停在消防站门口、轨道边的，因为乘客语气很平静；这类情况看车辆状态的规则一条没漏。所以车辆状态交给规则、听话交给大模型，合起来漏得最少。剩下漏掉的一条是英文，说同车的人讲了很不合适的话，让他很不舒服。

**看完结果后补算的一项**：拿掉关键词词表，只留车辆状态规则和大模型听出来的情况，漏 2 / 66 条、误报 0 / 60 条。也就是说，大模型从写好的清单里挑情况，比直接打等级可靠；词表在这次考试里只多救回 1 条，还带来了全部误报。保留词表，是因为大模型可能没有回应。这一项没有事先计划，只作参考。

## 5. 同样的人手，排法不同差多少（仿真）

5 名协助人员、490 辆车、约 79% 的时间在忙时：

| 排法 | 紧急求助平均等待 | 最慢的 5% 紧急求助超过 | 不急的平均等待 |
|---|---|---|---|
| 先到先处理 | 128 秒 | 561 秒 | 127 秒 |
| 关键词规则 | 36 秒 | 149 秒 | 137 秒 |
| 大模型直接定级 | 55 秒 | 251 秒 | 135 秒 |
| 规则加大模型 | 30 秒 | 128 秒 | 138 秒 |
| 假如全判对 | 29 秒 | 126 秒 | 138 秒 |

**主要的改善来自规则。** 仿真里约 72% 的紧急求助是车停在路口、人行横道、轨道边这类地方，看车辆状态就知道，不用听乘客说话。先到先处理换成关键词规则，最慢的 5% 从超过 561 秒降到超过 149 秒；再加大模型，降到超过 128 秒。

要让 95% 的紧急求助在规定时间内有人接，5 个人大约最多能看几辆车（动手前定的目标是 30 秒，60 秒和 120 秒是另外算来参考的）：

| 时间目标 | 先到先处理 | 关键词规则 | 规则加大模型 |
|---|---|---|---|
| 30 秒 | 253 | 273 | 273 |
| 60 秒 | 277 | 323 | 327 |
| 120 秒 | 323 | 440 | 468 |

**怎么读**：分急缓主要在忙的时候有用。目标定到 30 秒时，光靠排队帮不了多少，因为正在处理的求助不会被打断，还是得留出空闲的人。

**哪些是数据，哪些是假设**：停车次数、完成单数、停在要害位置的比例来自运营商 B 的公开表。每 100 单 5 次乘客求助、其中 5% 紧急、一次平均处理 4 分钟，都是假设。换掉假设后，2 分钟目标下的最多车数：

| 改哪个假设 | 改成 | 先到先处理 | 关键词规则 | 规则加大模型 |
|---|---|---|---|---|
| 每 100 单求助次数 | 2 | 492 | 683 | 702 |
| 每 100 单求助次数 | 10 | 202 | 269 | 300 |
| 求助里紧急的比例 | 0.02 | 323 | 460 | 480 |
| 求助里紧急的比例 | 0.1 | 319 | 421 | 448 |
| 一次处理几分钟 | 2.0 | 784 | 1140 | 1210 |
| 一次处理几分钟 | 6.0 | 194 | 234 | 238 |
| 高峰是平时的几倍 | 2.0 | 159 | 218 | 234 |

**这些车数不能拿去定人手**：停不到 2 分钟的求助公开表里没有，没算进去，所以车数偏多。媒体报道过的真实配置是大约 40 多辆车配 1 名在岗人员（[2026 年，一家运营商](https://www.yahoo.com/news/articles/waymo-defends-remote-assistance-workers-215835600.html)）和 15 至 20 辆配 1 名（[2023 年，另一家](https://www.nbcbayarea.com/news/business/money-report/cruise-confirms-robotaxis-rely-on-human-assistance-every-four-to-five-miles/3363333/)）；这两条只读到搜索摘要。

仿真和排队论公式对过：490 辆车时，先到先处理的平均等待，公式 125.9 秒，仿真 127.8 秒。

## 6. 文档

- [需求文档](docs/requirements-doc.md)：用户、流程、边界、指标、分步上线、停用条件
- [换到靠左行驶、高温多雨的城市要改什么](docs/overseas.md)
- [一页设计](docs/design.md)：写规则之前定下的等级和评价办法
- [外部资料清单](config/sources.json)、[原始文件网址和校验值](config/raw_files.json)

## 7. 重算和测试

```
pip install -r requirements.txt
python run_all.py                # 下载约 0.4 GB 官方表，全部重算，约 5 到 15 分钟（不重新调用大模型）
python run_all.py --from-saved   # 只用仓里的数据重算打分、仿真、网页和说明
python -m pytest -q
```

大模型的回答存在 `data/model_test.jsonl`。要重新问一遍，装好 Ollama 后跑 `scripts/s04_write_messages.py` 和 `scripts/s05_run_models.py`。

故意改坏 30 处关键代码，测试抓到 30 处（[明细](results/mutation.json)，由 `scripts/mutation_check.py` 生成）。

代码用 MIT 许可。官方表的一般信息属公有领域（[网站使用条件](https://www.cpuc.ca.gov/about-cpuc/conditions-of-use)），原始表不放在仓里，只放汇总；少于 100 单的地点不列。作者 Wenjie Luo。设计、代码、场景和核对由 AI 助手协助完成。

---

## English summary

**What it is.** An analysis of public robotaxi reports filed with the California Public Utilities Commission, plus a clickable prototype that puts urgent help requests first for remote-assistance staff.

**What the public data shows.** For operator B (Zoox, free driverless pilot, Jul–Sep 2026), the median time from request to pickup was 22.3 minutes over 42,692 completed rides. It reported 1,551 stops of two minutes or longer that needed outside help, 3.6 per 100 rides, and 74% of those with visible details were in a travel lane. For operator A (Waymo), 49.2% of miles in 2026-09 carried no passenger. The two operators are at different stages and are not compared.

**Prototype result.** On 126 model-written messages, keyword rules rated 12 of 66 urgent requests as non-urgent. Adding a small local language model brought that to 1, with the same number of false alarms (2 of 60). Drafted replies did not pass review (16 of 59 were off-topic or offered something staff could not do), so fixed wording is the default. The model can only raise urgency, never lower it, and a person approves every reply.

**Main limits.** The messages are not from real passengers, and the same AI assistant wrote both the scenarios and the rules, which flatters the result. Contact rates and handling times in the staffing simulation are assumptions. In that simulation most of the gain over first-come-first-served comes from the fixed rules; the language model adds only a little. Nothing is connected to a vehicle.
