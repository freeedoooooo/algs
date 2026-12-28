# Groovy 动态脚本 OOM 定位复盘：从现象到根因的证据链

> 阅读方式：本文按「问题背景与现象 → 逐步定位分析 → 机理深化 → 判断复核 → 总结结论 → 待验证」的顺序展开，以原始 PDF / DOCX 中的截图为证据逐图分析，明确区分哪些判断成立、哪些需要修正。图解版见 `复盘-Groovy动态脚本OOM.html`；所有截图均为原图，取自 `groovy脚本导致的oom定位及解决.docx` 内嵌图片，编号沿用原图序号 `imageNN`，便于回查 PDF。

**目录**

- [一、问题背景与现象](#一问题背景与现象)
- [二、逐步定位分析（逐图取证）](#二逐步定位分析逐图取证)
- [三、机理深化：为什么会这样](#三机理深化为什么会这样)
- [四、原材料判断复核与修正清单](#四原材料判断复核与修正清单)
- [五、总结结论](#五总结结论)
- [六、仍待验证与后续动作](#六仍待验证与后续动作)
- [附录：证据索引](#附录证据索引)

---

## 一、问题背景与现象

### 1.1 任务背景

数据准备任务（c1-data 定时任务、指标计算）在执行指标计算时出现内存异常。任务通过动态执行 Groovy 脚本完成指标逻辑，因此涉及脚本编译、类加载与元类方法索引构建。

原始排查记录最初使用**全局静态类加载器**，随后逐步调整为「每次计算新建类加载器并主动回收资源」，最终定位到「主动释放 `GroovyShell / ClassLoader`」这一关键动作。

### 1.2 是什么问题：现象定性

**图 1｜image1：基线 `jstat -gc 1 2000 5`（pingjia-VMware-Virtual-web-2）**

![image1：基线 jstat -gc 输出](assets/evidence/01-baseline-jstat.png)

- `OC=2,796,544 KB`、`OU=2,776,146 KB` → 老年代占用 **99.27%**；
- `YGC=6339`、`FGC=765`、`YGCT=145.728s`、`FGCT=1539.571s`、`GCT=1685.299s` → **Full GC 占全部 GC 时间的 91.35%**；
- 5 次采样（间隔 2 秒）数值**完全不变**，进程已陷入连续 FGC 卡顿。

**现象定性**：这不是偶发 GC 抖动，也不是单纯的「OOM 崩溃」，而是**老年代与 Metaspace 双高、动态类加载/卸载异常、Full GC 高频且无法有效释放内存**的复合型内存故障，已具备明确的 OOM 风险。用户正文记录的「FGC 从 710 到 765」正是向 image1 这一状态演进的过程。

| 观测维度 | 现象 | 证据 |
|---|---|---|
| 老年代 | 计算完成后仍无法被 FGC 回收，最高 99.27% | image1 |
| Full GC | 高频，FGCT 占 GCT 91.35% | image1 |
| 动态类 | 已载入类持续爬升，已卸载类长期为 0 或极低 | image10、image15 |
| Metaspace | 使用率逼近阈值，触发 FGC 并伴随类卸载 | image25 |

### 1.3 原始材料与证据口径

| 材料 | 性质 | 用途 |
|---|---|---|
| `groovy脚本导致的oom定位及解决.pdf` | 26 页图片型导出件，含 36 张截图 | 过程还原的主要依据，逐页渲染核对 |
| `groovy脚本导致的oom定位及解决.docx` | 同源 Word 版，250 个正文块 + 36 张内嵌图 | 提取正文转录与原始高清截图 |
| `groovy脚本导致的oom定位及解决.md` | 后续整理版分析，15 节 | 结论对照与严谨性校验 |

---

## 二、逐步定位分析（逐图取证）

> 以下按原始排查的时间线推进。每节固定三段式：**图上读到什么 → 能证明什么 → 对原判断的影响**。

### 2.1 第一轮对照：静态加载器 → 每次新建并回收

**图 2｜image3：静态类加载器 `jmap -histo 1 | head -n 10`**

![image3：静态类加载器 jmap -histo](assets/evidence/02-histo-static.png)

**图 3｜image4：每次新建并回收类加载器 `jmap -histo 1 | head -n 10`**

![image4：每次新建并回收类加载器 jmap -histo](assets/evidence/03-histo-perrun.png)

**图上读到什么**
- image3（pingjia 机器）：TOP1 `MetaMethodIndex$Entry` **10,311,310 实例 / 577,433,360 B**；`LinkedHashMap$Entry` 7,438,022；`[Ljava.lang.Object;` 7,903,074；`FastArray` 6,909,731；
- image4（Bank-AI-Credit-5142 机器）：TOP1 变为 `[C` **967,582 实例 / 70,062,368 B**；`Method` 226,344；`WeakReference` 349,299。

**能证明什么**：Groovy 元数据类在静态加载器场景下占据绝对主导；改变策略后从 TOP10 退出，说明主要矛盾确与动态脚本的类/方法元数据相关。

**对原判断的影响（方法学纠正）**：两张图来自**不同主机、不同 JVM 水位**（image1 中 MC 约 619 MB，image4 对应机器 MC 仅约 129 MB），因此「实例数下降 90.62%」只能描述为**量级差异**，不能当作严格因果对照。严格对照见 2.7 节的 image28 → image24。

### 2.2 执行期压力：Eden 反复打满，OU 与 MC 同步上涨

**图 4｜image7：`jstat -gc 1 2000 20`，红框高亮 EU 与 OU**

![image7：jstat -gc 红框高亮 EU 与 OU](assets/evidence/04-jstat-eu-ou-growth.png)

**图上读到什么**
- `EU` 在 167008.7 → 1048322.2 KB 之间反复冲顶（Eden 容量 1,048,576 KB）；
- `OU` 从 297152.0 → 1550336.0 KB，**+1223.8 MB**；
- `MC` 从 137351.9 → 352076.0 KB，**+209.7 MB**；
- `YGC` 291 → 330（约 39 次），期间 `FGC` 保持 6；`S0U/S1U` 峰值仅约 100 MB。

**能证明什么**：任务执行期间对象分配速率极高，每次 YGC 都有大量对象存活并晋升；同时类元数据（MC）同步持续膨胀。

**对原判断的影响**：推翻「初期新生代放不下一部分对象直接晋升」——Survivor 区 S0C/S1C 各 512 MB，实际占用不足 1/4，无溢出迹象。更合理的解释是**对象在任务周期内持续存活、达到年龄阈值后晋升**，叠加高分配速率。

### 2.3 关键反证：YGC 可以快速回收

**图 5｜image9：增量快照标注「YGC 可以快速回收」（pid 8448）**

![image9：增量快照标注 YGC 可以快速回收](assets/evidence/05-ygc-can-reclaim.png)

**图上读到什么**：红框标注「YGC 可以快速回收」，总量变化 **-6,885,638 实例 / -363,561,840 字节**；减少量 TOP 项全部是 Groovy 元数据类（`MetaMethodIndex$Entry` -987,224 实例、`BoundMethodHandle$Species_L4IL4`、`CachedCallSite$1`、`FastArray` 等）。

**能证明什么**：Young GC 机制本身工作正常，一次 YGC 即可回收数百万个 Groovy 元数据对象。

**对原判断的影响（机制纠正）**：原材料「老年代用到了新生代对象，导致 YGC 无法清理干净、E 区占用飙升」与本图正面冲突。Eden 在 YGC 后必然清空，跨代引用只影响**哪些对象存活并晋升**，不会让 E 区「清不干净」；E 区飙升的真实含义是**新对象创建太快**。

### 2.4 类卸载证据：已载入类持续爬升，已卸载类长期为 0

**图 6｜image10：pid 25440 监控曲线**

![image10：pid 25440 监控曲线](assets/evidence/06-class-load-never-unload.png)

**图 7｜image15：pid 26612 监控曲线（已卸载类 0）**

![image15：pid 26612 监控曲线，已卸载类 0](assets/evidence/07-metaspace-0-unloaded.png)

**图上读到什么**
- image10（pid 25440）：已载入类总数从约 20,000 **线性增长至 42,849**，已卸载类总数仅 **272**；堆大小在 2 GB 上限内锯齿状反复触顶回落；
- image15（pid 26612）：已载入类 **19,449** 单调上升，**已卸载类总数 0**；堆使用量在 250~950 MB 间高频锯齿（右上角图例为「堆 大小 / 使用的 堆」，非 Metaspace）。

**能证明什么**：动态类「只加载、不卸载」，是 Metaspace 持续抬高与类元数据堆积的直接证据。

**对原判断的影响（纠正两轮改动混淆）**：多轮监控中已卸载类为 0 或极低，说明第一轮「每次新建类加载器」**并未建立类卸载闭环**；单靠新建加载器而不解除引用，GC 仍无法卸载这些类。

### 2.5 FGC 触发原因：Metaspace 阈值与人工 FGC 剖面

**图 8｜image25：`jstat -gcutil 11628 3000 100`，FGC 0→1**

![image25：jstat -gcutil 11628，FGC 0→1](assets/evidence/10-fgc-metaspace-trigger.png)

**图上读到什么**：FGC=0 阶段 `M` 从 90.35% 爬升至 **93.81%**、`O` 稳定 86.08%、`YGC=63`；下一次采样 `FGC 0→1`、`YGC 63→64`、**`M 93.81% → 7.51%`**、`O 86.08% → 84.15%`。

**能证明什么**：Metaspace 逼近阈值触发 FGC，并伴随大量类被卸载（M 骤降 86 个百分点，老年代仅降 1.93 个百分点）。这是「Metaspace 阈值触发型 FGC」最干净的一条证据。

**图 9｜image35：`jstat -gcutil 1 1000 10` 与 `jcmd 1 GC.run`**

![image35：jstat -gcutil 与 jcmd 1 GC.run](assets/evidence/11-jcmd-gc-run.png)

**图上读到什么**：上半段 `FGC=4, O=87.00%, M=93.70%`；中间明确执行 **`jcmd 1 GC.run`**；下半段 `FGC=5`，**`O 87.00% → 3.47%`**，**`M 93.70% → 93.37%`**（几乎不降）。

**能证明什么**：这是一次**人工触发**的 Full GC，能把老年代从 87% 清到 3.47%，却几乎清不动 Metaspace——证明在全局静态类加载器下，堆对象可回收，但**类元数据与类加载器无法卸载**。

**对原判断的影响（两处修正）**：
1. 「full gc 全部都是由 metaspace 到达阈值触发的」**证据不足**：image25 只能确认*至少存在* Metaspace 触顶型 FGC；image1 老年代 99.27% 满且 FGCT 占 GCT 91.35%，原材料又未附含触发原因的 GC 日志，无法断言「全部」。
2. image35 是人工触发，**不能**作为「老年代容量自动触发 FGC」的证据（上一版复盘曾误判，此处更正）；但它更直接地锁定了根因位置：**释放失败发生在类卸载链路，而非普通堆对象回收链路**。

### 2.6 API 选型辨析：AI 问答截图的适用边界

**图 10｜image19 / image20：两种 Groovy 加载路径对比**

![image19：两种 Groovy 加载路径对比（上）](assets/evidence/08-groovy-api-compare-1.png)
![image20：两种 Groovy 加载路径对比（下）](assets/evidence/09-groovy-api-compare-2.png)

**图上读到什么**：问答截图对比 `groovyShell.parse` 与 `groovyClassLoader.parseClass`，认为后者不额外创建 Script 实例、不绑定 Binding/ClassLoader 状态、编译更轻量、适合缓存纯类对象。

**能证明什么**：提示应减少 `GroovyShell` 长期持有 Binding/ClassLoader 状态，与「主动释放 GroovyShell ClassLoader」方向一致。

**对原判断的影响（适用边界）**：
1. 两张图自己已承认「两者最终都创建 Script 实例并注入 Binding」，且 `GroovyShell.parse` 底层同样调用 `GroovyClassLoader.parseClass` 编译，差异主要在**是否额外实例化上下文状态**，而非编译算法本身；
2. 图中「方法 2 适合缓存（线程安全）」不严谨：`GroovyClassLoader` 并发编译需外部同步，缓存的 `Class<? extends Script>` 若被静态变量长期持有，同样阻止 ClassLoader 卸载；
3. 因此这段 AI 回答仅作**辅助参考**。真正的根因证据是 image25、image26 与 image24，而非 API 名称本身——这与原材料自己列出的「脚本静态变量保活 clazz」待验证项呼应。

### 2.7 修复与闭环验证：同进程 heapdump + 已卸载类 + 实例归零

**图 11｜image28：优化前 heapdump（pid 11628，`c1-data.250606.hprof`）**

![image28：优化前 heapdump 实例视图](assets/evidence/12-heapdump-before.png)

**图 12｜image24：优化后 heapdump（同一 pid 11628）**

![image24：优化后 heapdump 实例视图](assets/evidence/13-heapdump-after.png)

**图上读到什么**
- image28（按大小降序）：`MetaMethodIndex$Entry` **10,753,647 实例 / 1,075,364,700 B（24.8%）**；`Object[]` 7,999,272 / 400,866,216；`FastArray` 7,206,374 / 420,172,722；
- image24（按实例数降序）：TOP1 变为普通 `char[]` 158,014 / 17,078,670；`MetaMethodIndex$Entry` 降至 **36,215 实例 / 3,821,500 B（2.4%）**。

**能证明什么**：**实例数下降 99.66%（296.94 倍），字节数下降 99.64%（281.40 倍）**。这是全份材料中最严格的一组前后对照（同进程、同 heapdump 文件），直接量化治理效果。

**图 13｜image26：优化后监控（已卸载类 584）**

![image26：优化后监控，已卸载类 584](assets/evidence/14-unloaded-584.png)

**图 14｜image34：`INDEX_*` 实例视图**

![image34：INDEX_* 实例数仅刚执行指标为 1](assets/evidence/15-index-instances.png)

**图上读到什么**
- image26：已载入类总数 **18,329**（出现回落），**已卸载类总数 584**；右上角为**堆使用量**（上限 2,147,483,648 字节，已使用 273,182,720 字节），在约 100~900 MB 间锯齿波动并出现骤降——**不是 Metaspace 曲线**（更正上一版误读）；
- image34：`INDEX_022626565` 实例数 **1**，其余 `INDEX_*` 全部为 **0**；结合 image23 / image30–33，`Script_*` 动态类在 FGC 后实例数也基本归零。

**能证明什么**：动态类已完成「创建 → 使用 → 回收 → 卸载」闭环。判断修复有效应同时看三项：**已卸载类总数增长、动态类实例归零、再次执行后新指标可重新创建并回收**，而非只看 FGC 次数。

---

## 三、机理深化：为什么会这样

### 3.1 故障机理对照：原假设 vs 证据支持的机制

**图 15｜故障机理对照图**

![故障机理对照图](assets/diagrams/01-failure-mechanism.svg)

读图要点：两条压力线并行——**A 堆对象压力线**（高分配速率 → 频繁 YGC 与晋升 → 老年代高位）与 **B 类元数据压力线**（全局静态加载器 → 类无法卸载 → Metaspace 逼近阈值）。根因在 B 线，A 线是放大因素；原假设把 A 线表现误归因为「YGC 清理不干净」，与 image9 直接冲突。

### 3.2 类加载器生命周期对比

**图 16｜类加载器生命周期对比图**

![类加载器生命周期对比](assets/diagrams/02-classloader-lifecycle.svg)

读图要点：左侧全局静态加载器下「堆能清、类不清」，image35 的 `jcmd 1 GC.run` 是最直接的剖面证据；右侧短生命周期 + 主动释放后闭环建立，image26 的「已卸载类 584」与 image24 的「元数据 -99.66%」相互印证。

### 3.3 专题：类卸载失败为何同时锁死 Metaspace 与老年代

**直接回答：是的。**「动态 Groovy 脚本的类加载器生命周期与卸载链路失效」不仅使 Metaspace 降不下来，也会使**老年代中由类及其关联对象占据的那部分内存降不下来**。但需区分老年代的两类成分：「被类引用链钉死的部分」与「业务对象高分配速率晋升的部分」，本问题直接锁死前者并放大后者。

**图 17｜类卸载失败同时锁死 Metaspace 与老年代的引用链**

![类卸载失败同时锁死 Metaspace 与老年代的引用链](assets/diagrams/04-heap-metaspace-coupling.svg)

#### 3.3.1 对象布局：元数据在 Metaspace，但「类对象与元数据索引对象」都在堆里

常见误解是「元数据问题只影响 Metaspace，与老年代无关」。按 HotSpot（JDK 8+）布局：

| 内容 | 所在区域 | 是否随类卸载释放 |
|---|---|---|
| `ClassLoader` 实例 | **Java 堆（老年代）** | 仅当自身不可达时回收 |
| `java.lang.Class<?>` 实例 | **Java 堆（老年代）** | 仅当 ClassLoader 可卸载时回收 |
| `Method` / `Field`、Groovy `MetaMethodIndex$Entry`、`FastArray`、`LinkedHashMap$Entry`、脚本静态字段引用对象、`Binding`、Script 实例 | **Java 堆（老年代）** | 由 Class / ClassLoader 引用链保活，链断才能回收 |
| Klass 结构、方法字节码与元数据、常量池、符号表 | **Metaspace（本地内存，非堆）** | 仅在 ClassLoader 卸载时整体释放 |

**一个不可卸载的 ClassLoader，同时锚定了「堆内的 Class 与元数据索引对象」和「Metaspace 内的类元数据」两条链**——这不是两个独立故障，而是同一条 GC Root 引用链的两个投影。

#### 3.3.2 引用链如何形成

```
GC Root（全局静态字段 / 单例）
  └→ ClassLoader 实例（堆·老年代，永远可达）
       ├→ ClassLoader.classCache / classes 集合
       │    └→ Class<?> 实例（堆·老年代）
       │         ├→ MetaMethodIndex$Entry / FastArray / Method / LinkedHashMap$Entry（堆·老年代）
       │         ├→ 脚本静态字段（static clazz、缓存 Map、上下文）→ 业务对象（堆·老年代）
       │         └→ Klass / 方法元数据 / 常量池 / 字节码（Metaspace）
       └→ GroovyShell / Binding / Script 实例（堆·老年代）
```

JVM 判定类可卸载需同时满足：① 该类所有实例已回收；② 加载它的 ClassLoader 已不可达；③ 该类对象未被任何强引用持有。全局静态 ClassLoader 使条件 ② 永久不满足，条件 ③ 又因 classCache、方法索引缓存与脚本静态变量而难以满足，于是**堆内与 Metaspace 两侧同时无法释放**。

#### 3.3.3 Groovy 动态脚本为何放大堆内占用

Groovy 每个脚本类运行时都要构建元类（MetaClass）与方法索引，这些结构全部是**堆对象**：`MetaMethodIndex$Entry`（方法分派索引）、`FastArray` / `LinkedHashMap$Entry` / `Object[]`（元类缓存容器）、`char[]` / `String`（源码与类名）、`Method` / `BoundMethodHandle$Species_L4IL4`（反射与调用点句柄）、脚本静态变量与 `Binding`（若缓存 `TB_*` 的 `clazz` 会把业务对象一并钉在老年代）。

image3 中仅 TOP5 就是约 **1.46 GB** 堆内 Groovy 元数据相关对象；image28 中 `MetaMethodIndex$Entry` 1.075 GB + `FastArray` 420 MB + `Object[]` 400 MB ≈ **占堆 43.7%**。这些都不是 Metaspace，而是实打实的老年代堆内存。

#### 3.3.4 证据对照与实践含义

| 证据 | 堆（老年代）表现 | Metaspace 表现 | 说明 |
|---|---|---|---|
| image1（基线） | `OU/OC=99.27%`，FGCT 占 GCT 91.35%，5 次采样不变 | `MC=619432 KB`、`MU=377417.8 KB` | 双线锁死，连续 FGC |
| image35（人工 FGC） | `jcmd 1 GC.run` 后 `O 87.00%→3.47%` | `M 93.70%→93.37%`（几乎不降） | **分离两类内存**：业务堆对象可回收，类元数据钉死 |
| image28 → image24 | `MetaMethodIndex$Entry` 10,753,647 / 1.075 GB → 36,215 / 3.82 MB（-99.66%） | 类卸载后元数据释放 | 释放 ClassLoader 后堆内元数据对象随之消失，证明同源 |
| image26（优化后） | 堆使用量约 850 MB → 约 100 MB | 已卸载类 0 → 584，已载入类回落 | 两条链同时断裂的闭环证据 |

**精确边界**：
1. **被类引用链钉死的部分**（`Class`、`MetaMethodIndex$Entry`、`FastArray`、静态缓存）：由 ClassLoader 失效直接造成，FGC 清不掉，必须释放 ClassLoader 才能回收；
2. **业务对象晋升的部分**：由高分配速率与任务周期内存活造成（image7：39 次 YGC 内 `OU +1223.8 MB`），并非永久泄漏，image35 中 O 清到 3.47% 即证明任务结束后可回收，但它推高水位并与第 1 类叠加放大 FGC。

**实践含义**：只调 Metaspace 参数无效（扩大 Metaspace 只推迟阈值，堆内元数据对象仍被同一引用链钉死）；判断修复生效必须同时看**已卸载类总数、Metaspace 使用率回落、堆内 Groovy 元数据对象数、动态类实例归零**四项，只看 FGC 次数或 O 水位都可能误判。

---

## 四、原材料判断复核与修正清单

### 4.1 原材料中 5 处需要修正的判断

| # | 原材料中的判断 | 判定 | 证据截图 | 修正后表述 |
|---|---|---|---|---|
| 1 | 「full gc 全部都是由 metaspace 到达阈值触发的」 | **证据不足，表述绝对** | image1、image25、image35 | 可确认**至少存在** Metaspace 阈值触发型 FGC（image25）；image1 老年代 99.27% 满、FGCT 占 GCT 91.4%，且未附含触发原因的 GC 日志，不能断言「全部」 |
| 2 | 「老年代用到了新生代对象，导致 YGC 无法清理干净，E 区占用迅速飙升」 | **机制性错误** | image9、image7 | YGC 后 Eden 会被清空，跨代引用只影响「哪些对象存活并晋升」；image9 直接标注「YGC 可以快速回收」。E 区飙升真实含义是**分配速率极高** |
| 3 | 「初期新生代放不下的对象直接晋升到老年代」 | **与 jstat 数据不符** | image7、正文 jstat | Survivor 区 S0C/S1C 各 512 MB，实测 S0U/S1U 峰值仅约 100~134 MB，无溢出证据；OU 上涨更符合「持续存活 → 年龄晋升」 |
| 4 | 「改为每次都创建类加载器，并主动回收资源」与最终「主动释放 GroovyShell ClassLoader」混作一次改动 | **混淆两轮不同动作** | image10、image15、image26 | 第一轮期间已卸载类仍长期为 0（最多 272/42,849）；出现已卸载类 584 是在后续**主动释放 GroovyShell ClassLoader** 之后 |
| 5 | 直接采用 AI 问答截图（image19/20）作为 API 选型依据 | **仅可作辅助参考，有适用边界** | image19、image20 | `groovyShell.parse` 底层同样经 `GroovyClassLoader.parseClass` 编译；「parseClass 线程安全」表述不严谨；**泄漏由 ClassLoader 生命周期与引用释放决定，而非 API 名称本身** |

### 4.2 对上一版复盘（Word）的两处自我修正

- **误读 A**：将 image26 右上角曲线写成「Metaspace 从 850 MB 降至 250 MB」。原图图例实为「堆 大小 / 使用的 堆」，上限 2,147,483,648 字节（2 GB），展示的是**堆使用量**骤降；该图并未给出 Metaspace 数值。
- **误读 B**：将 image35 的 FGC 4→5 判为「老年代容量触顶自动触发」。截图明确显示该次 FGC 由 `jcmd 1 GC.run` **人工触发**，不能作为自动 FGC 触发原因的证据，但它是「堆可回收、类不可卸载」的极佳反证。

---

## 五、总结结论

**图 18｜总结结论三问三答图**

![总结结论三问三答图](assets/diagrams/03-summary-conclusion.svg)

### 5.1 最后问题是什么导致的（最终根因）

**最终根因是动态 Groovy 脚本的类加载器生命周期与卸载链路失效**：使用全局静态 `ClassLoader`（并复用 `GroovyShell`），执行完成后未主动解除对 `GroovyShell / ClassLoader` 的引用，导致每次指标计算生成的 `Script_*`、`index_*` 动态类及其方法元数据（`MetaMethodIndex$Entry`、`FastArray`、`LinkedHashMap$Entry` 等）无法被卸载，持续堆积在 Metaspace 与堆内。

- 它不是普通业务对象堆泄漏，也不是 GC 参数配置错误；**高频 Full GC 与 OOM 风险只是症状**。
- 直接证据：image35 中人工 FGC 后老年代 `O 87.00%→3.47%`（堆可清），而 Metaspace `M 93.70%→93.37%`（类元数据几乎不降）；image10 / image15 中已载入类持续爬升至 42,849 / 19,449，已卸载类却仅 272 或 0。

### 5.2 为什么会产生（三层机制）

1. **类卸载条件从设计上被切断**：JVM 卸载类要求「实例已回收 + ClassLoader 不可达 + 类无强引用（静态字段、缓存、ThreadLocal、Binding 等）」。全局静态 ClassLoader 与进程同生命周期、永远可达，因此它加载的所有动态类与元数据都永久驻留，每执行一次指标就多一批类（image28：`MetaMethodIndex$Entry` 10,753,647 实例 / 1.075 GB）。
2. **两条压力线叠加放大为高频 FGC**：
   - 元数据线：Metaspace 使用率由约 90% 爬升至 93.81% 逼近阈值，触发 FGC 并伴随类批量卸载（image25：`M 93.81%→7.51%`，`FGC 0→1`，`O` 仅 86.08%→84.15%）；
   - 堆对象线：指标计算期间分配速率高，Eden（1 GB）反复打满，YGC 频繁且存活对象持续晋升（image7：39 次 YGC 内 `OU +1223.8 MB`、`MC +209.7 MB`），老年代最终达 99.27%，Full GC 占全部 GC 时间 91.35%（image1）。
3. **工程成因（解释性推断，待结合代码确认）**：为复用编译结果、规避重复编译开销，常把 `GroovyShell / GroovyClassLoader` 做成全局静态单例；这在复用 Class 的同时把加载器生命周期绑定到应用进程，若脚本内再通过静态变量缓存 `TB_*` 的 `clazz` 或上下文，会形成额外强引用保活链。原材料未附业务代码，此层需以第 6 节引用链检查验证。

### 5.3 如何解决的（方案与验证）

1. **核心修复（治本）**：取消全局静态类加载器，改为每次执行创建短生命周期 `ClassLoader`；执行完成后**主动释放 `GroovyShell / ClassLoader` 引用**并清理 Binding、静态缓存，使 `Script.class` 及 `script_*`、`index_*` 动态类可卸载。API 层面优先 `GroovyClassLoader.parseClass` 获取纯类对象、减少带状态的 `GroovyShell.parse` 复用——但这是配套优化，**真正决定成败的是引用释放，而不是 API 名称**。
2. **辅助缓解（治标）**：调整 Metaspace 相关 JVM 参数，延缓阈值触顶、为类卸载争取稳定窗口；不能替代加载器治理。
3. **闭环验证（三项判据全部成立）**：
   - 类卸载：已卸载类总数 **0 → 584**，已载入类 18,329 并出现回落（image26）；
   - 元数据收敛：同进程 heapdump `MetaMethodIndex$Entry` **10,753,647 实例 / 1.075 GB → 36,215 实例 / 3.82 MB**（实例 -99.66%、字节 -99.64%，image28→image24）；
   - 动态类实例：dump 触发 FGC 后 `Script_*` / `INDEX_*` 实例基本归零，再次执行仅新指标保留 1 个实例（image34、image23）。

### 5.4 一句话结论

> 本次问题不是普通堆泄漏，而是**动态脚本类加载器生命周期与卸载链路失效**，导致 Metaspace 与老年代中类相关堆对象同时锁死；叠加执行期高分配速率与晋升，表现为高频 Full GC 与 OOM 风险。治理关键是**短生命周期 ClassLoader + 主动释放 GroovyShell/ClassLoader**，Metaspace 参数仅作辅助缓解。

---

## 六、仍待验证与后续动作

| 待验证项 | 建议方法 | 判定标准 |
|---|---|---|
| Java 侧 `GroovyShell` 与脚本内 `new GroovyShell` 的 ClassLoader 是否一致 | debug 具体脚本，查看对象内存地址与 `getClassLoader()` 引用 | 若不一致，需对两条链路分别释放 |
| 脚本静态变量是否保活 `TB_*` 相关 `clazz`，导致 `Script_*` 残留 | `jcmd 1 GC.class_histogram`、`jmap -histo:live 1`；关键执行点断点观察静态字段引用链 | 若 FGC 后 `Script_*` / `TB_*` 实例仍 >0 且引用链指向静态字段，需清理静态缓存 |
| 是否存在非 Metaspace 原因的自动 FGC | 开启带原因的 GC 日志（如 `-Xlog:gc*=info`），记录 `[Metadata GC Threshold]` 与 `[Allocation Failure]` | 以日志原因字段定量区分两类 FGC，替代「全部由 Metaspace 触发」的推断 |
| 指标报错重试是否放大类加载 | 结合 image36「未定位到表格」等报错，统计报错次数与已载入类增长曲线相关性 | 若强相关，需在失败路径同样执行 ClassLoader 释放 |

---

## 附录：证据索引

| imageNN | 资源文件 | PDF 页 | 核心用途 |
|---|---|---|---|
| image1 | `01-baseline-jstat.png` | p1–p2 | 基线：老年代 99.27%、FGCT 占 GCT 91.35% |
| image3 / image4 | `02-histo-static.png` / `03-histo-perrun.png` | p3–p4 | 两种策略 jmap 量级对照（非严格对照） |
| image7 | `04-jstat-eu-ou-growth.png` | p7 | EU 打满、OU +1223.8 MB、MC +209.7 MB、Survivor 未溢出 |
| image9 | `05-ygc-can-reclaim.png` | p8 | 反证「YGC 清理不干净」 |
| image10 / image15 | `06-class-load-never-unload.png` / `07-metaspace-0-unloaded.png` | p9 / p11 | 已载入类爬升、已卸载类 0 |
| image19 / image20 | `08-groovy-api-compare-1.png` / `09-groovy-api-compare-2.png` | p13 | API 对比（辅助参考，有适用边界） |
| image25 | `10-fgc-metaspace-trigger.png` | p19 | M 93.81%→7.51%，Metaspace 阈值触发型 FGC |
| image35 | `11-jcmd-gc-run.png` | p26 | `jcmd 1 GC.run` 人工 FGC：O 清、M 不清 |
| image28 / image24 | `12-heapdump-before.png` / `13-heapdump-after.png` | p21 / p18 | 同进程严格对照：元数据 -99.66% |
| image26 | `14-unloaded-584.png` | p20 | 已卸载类 584，堆使用量骤降 |
| image34 | `15-index-instances.png` | p25 | 仅刚执行指标保留 1 个实例 |
