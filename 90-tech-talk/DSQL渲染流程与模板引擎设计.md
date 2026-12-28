# DSQL 渲染流程与模板引擎设计

> 更新：2026-12-28。面向后端维护者，解释 `component/dsql` 及其调用方 `ComDsqlQueryAggregate` 的渲染链路，重点剖析模板引擎、词法分析、递归下降解析器与背后的编译原理，配图示与具体示例。
> 代码位置：`dib-agent-service-data/dib-agent-service-data-web/src/main/java/com/dib/agent/data/web/component/dsql/`（6 个类，1233 行）与 `aggregate/dsql/ComDsqlQueryAggregate.java`。

---

## 1. 总体定位：一个解释器

DSQL 做的事情，本质是**解释执行一套自定义的动态 SQL 模板语言**：

- 输入：SQL 模板字符串（含 `#if/#elseif/#else/#end` 分支指令与 `#{param}` 参数占位符）+ 运行时参数 Map；
- 输出：可直接交给数据库执行的两版 SQL（执行版 `execSql` + 展示版 `displaySql`）、有序绑定值 `bindValues`、以及每个条件分支的决策明细 `decisions`。

### 1.1 编译器与解释器：两条执行路径

编译原理中，编译器与解释器的根本分歧是**翻译产物是否独立存在、翻译与执行是否分离**：

```mermaid
flowchart LR
    subgraph C["编译器 Compiler · 先翻译，后执行"]
        direction LR
        C1["源代码 .c"] --> C2["编译器<br/>一次性全量翻译"] --> C3["目标程序 .exe"] --> C4["CPU 直接运行"] --> C5["结果"]
    end
    subgraph I["解释器 Interpreter · 边翻译，边执行"]
        direction LR
        I1["源代码 .py"] --> I2["解释器<br/>逐句翻译立即执行"] --> I3["结果"]
    end
```

文字版对照（便于快速扫读）：

```
编译器：源代码 .c ──[编译器 一次性全量翻译]──> 目标程序 .exe ──[运行]──> 结果
                     翻译一次，产物可反复运行；运行时不再需要编译器

解释器：源代码 .py ──[解释器 逐句翻译并立即执行]──> 结果
                     不产生独立目标程序；每次运行都要重新翻译一遍
```

| 维度 | 编译器 | 解释器 |
|---|---|---|
| 目标程序 | 生成独立文件 | 不生成 |
| 翻译时机 | 运行前一次性 | 运行时逐句 |
| 执行速度 | 快（直接跑机器码） | 慢（每次都要翻译） |
| 错误检查 | 编译期一次性全查 | 运行时逐句发现 |
| 依赖 | 运行时不需编译器 | 运行时必须有解释器 |
| 典型代表 | C / C++ / Go / Rust | Shell / 早期 BASIC |

> **现代语言多是混合模式**：Java 先 `javac` 编译成 `.class` 字节码，再由 JVM 解释 + JIT 热点编译；Python 先编译成 `.pyc` 缓存再解释执行；JavaScript 的 V8 引擎解析 + JIT。纯粹的"非编译即解释"已很少，更准确的说法是"先编译到中间表示，再看这个中间表示是纯解释还是被 JIT 编译"。

DSQL 没有生成任何可执行文件，每次请求都把模板字符串解析成结构、当场求值执行，因此属于**解释器**一侧。

### 1.2 编译前端五阶段映射

它完整实现了编译器前端的各个阶段，只是最终产物交给数据库执行：

| 编译原理阶段 | DSQL 对应实现 | 输入 → 输出 |
|---|---|---|
| 词法分析 | `SqlTemplateEngine.lex()`、`DsqlExpression.Parser.parsePrimary()` | 字符流 → Token 序列 |
| 语法分析 | `SqlTemplateEngine.evalIfChain()`、`DsqlExpression.Parser` | Token → 分支结构 / AST |
| 语义分析 | `DsqlParamBinder`、`DsqlSqlGuard` | 类型标准化、必填校验、只读安全校验 |
| 中间代码 / 优化 | `SqlCleaner.clean()` | 消除条件裁剪留下的语法残骸 |
| 目标代码生成 | `SqlTemplateEngine.appendTemplate()` | AST → `execSql` + `bindValues`、`displaySql` |
| 解释执行 | `ComDsqlQueryAggregate.doExecute()` | 渲染 SQL → Anyline/JDBC 查询 |

---

## 2. 完整渲染链路

四个入口共用同一条链路：

- `ComDsqlQueryAggregate.compile()` / `execute()`：存储模式，按 `sqlCode` 查库取模板、参数定义、数据源；
- `ComDsqlQueryAggregate.compileDraft()` / `executeDraft()`：草稿模式，直接使用请求体中的模板与参数定义，不查库。

两者先构造 `RenderContext(sqlCode, template, dataSourceCode, defs)`，再进入下列流程：

```mermaid
flowchart TD
    A["① resolveStored / resolveDraft<br/>构造 RenderContext"] --> B["② DsqlParamBinder.bind<br/>参数类型标准化 + 必填校验"]
    B --> C["③ SqlTemplateEngine.render"]
    C --> C1["lex：词法分析<br/>Token 列表 + 结构校验"]
    C1 --> C2["run：渲染主循环<br/>文本 → appendTemplate / #if → evalIfChain"]
    C2 --> C3["DsqlExpression.eval<br/>递归下降 + AST 后序求值"]
    C2 --> C4["SqlCleaner.clean<br/>两层语法残骸清理"]
    C4 --> D["④ DsqlSqlGuard.check<br/>仅 execute：只读单语句 + 黑名单"]
    D --> E["⑤ inlineTypedLiterals<br/>仅 execute：NUM/TIME 内联，TEXT/LIST 保留 ?"]
    E --> F["⑥ wrapPage / stripOrderBy / COUNT<br/>自管分页与计数"]
    F --> G["⑦ Anyline querys<br/>rootSqlMessage 下沉真实 SQLState"]
```

文字版（含缩进层级）：

```
① resolveStored / resolveDraft        构造 RenderContext
        ↓
② DsqlParamBinder.bind(raw, defs)    参数类型标准化 + 必填校验 → safe
        ↓
③ SqlTemplateEngine.render(tpl, safe)
   ├─ lex(tpl)                        词法分析：剥离注释 → Token 列表 + 结构校验
   ├─ run(0)                          渲染主循环
   │   ├─ 文本 Token → appendTemplate  #{param} 替换为 ? / 字面量，收集 bindValues
   │   └─ #if Token  → evalIfChain     条件链求值 → 只渲染命中分支
   │                    └─ DsqlExpression.eval()  递归下降解析 + AST 后序求值
   └─ SqlCleaner.clean()              两层清理：悬挂连接词 / 空 where / 重复连接词
        ↓
④ DsqlSqlGuard.check(execSql)        仅 execute 路径：只读单语句 + 危险语法拦截
        ↓
⑤ inlineTypedLiterals()              仅 execute：NUM/TIME 内联，TEXT/LIST 保留 ?
        ↓
⑥ wrapPage() / stripOrderBy() / COUNT 自管分页与计数
        ↓
⑦ Anyline service.querys()           执行；rootSqlMessage() 下沉真实 SQLState
```

另有保存时校验链路：`ComDsqlSqlAggregate.saveSql()` 调用 `SqlTemplateEngine.validate()` + `render(template, emptyMap())` + `DsqlSqlGuard.check()`，保证入库模板语法合法且为只读语句。

**关键顺序约束**：`DsqlSqlGuard.check()` 必须在 `render()` 之后执行，因为要检查的是条件分支裁剪后的最终 SQL；`inlineTypedLiterals()` 必须在 `check()` 之后，且必须与 `bindValues` 按下标一一对应。

---

## 3. 词法分析（Lexer）

词法分析的职责是把无结构的字符流切成有类别的 Token，并在此阶段完成结构性校验。先看它与语法分析如何接力。

### 3.1 从字符到语法树：两阶段流水线

以表达式 `flag == 'Y' && amount > 100` 为例：

```
原始输入 · 字符流
    f l a g   = =   ' Y '   & &   a m o u n t   >   1 0 0
        │
        │  ↓ 词法分析 Lexer：逐字符扫描，跳过空白，把字符聚合成 token
        ▼
阶段一产出 · Token 序列（线性）
    [Param(flag)] [EQ ==] [Literal('Y')] [AND &&] [Param(amount)] [GT >] [Literal(100)]
    此时只知道"有哪些词"，不知道"词之间如何组合、谁优先级高"
        │
        │  ↓ 语法分析 Parser：按优先级与结合性把 token 组织成树
        ▼
阶段二产出 · 语法树 AST（层级）
    Binary AND
    ├─ Binary EQ
    │  ├─ Param flag
    │  └─ Literal 'Y'
    └─ Binary GT
       ├─ Param amount
       └─ Literal 100
    此时才确定结构：== 与 > 先结合，&& 在根部
```

**六维度对比**：

| 维度 | 词法分析 Lexer | 语法分析 Parser |
|---|---|---|
| 输入 | 原始字符流 | Token 序列 |
| 输出 | Token（词素单元） | 语法树 AST |
| 处理单位 | 单个字符 | 整个 Token |
| 依据规则 | 正则 / 有限自动机 | 上下文无关文法 |
| 典型错误 | 非法字符、字符串未闭合 | 括号不匹配、缺少操作数 |
| DSQL 对应 | `lex()` / `parsePrimary()` | `parseOr~parseCompare` / `evalIfChain()` |

一句话判断：**词法分析回答"这句话由哪些词组成"，语法分析回答"这些词按什么结构组织"**。只有先知道 `==` 是一个比较运算符 token 而不是两个字符，语法分析才能谈"优先级"和"结合性"。

### 3.2 模板级词法分析：`SqlTemplateEngine.lex()`

`lex(String template)` 返回 `List<Token>`。`Token` 只有三个字段：`condType`（`null` 表示纯文本，否则是 `DsqlConditionTypeEnum` 的 `if/elseif/else/end`）、`text`（纯文本原文或条件表达式）、`line`（起始行号，用于报错定位）。

处理步骤：

1. **剥离注释**：`stripComments()` 用布尔状态机逐字符扫描，去掉 `--` 行注释与 `/* ... */` 块注释。与 `DsqlSqlGuard.stripComments()` 不同，这里**保留换行**（行注释用换行替代），使后续 `lineOf()` 计算的行号与原文一致。
2. **识别指令**：扫描到 `#` 时，用 `regionMatchesWord()` 对四个关键字做**忽略大小写 + 词边界**匹配（要求关键字后不是字母或数字，避免 `#ifx` 误匹配 `#if`）。
3. **提取条件表达式**：若命中 `if` 或 `elseif`，跳过空白后要求紧跟 `(`；用括号深度计数找到配对的 `)`，中途跳过 `#{...}` 整段以免其中的括号干扰计数。括号内的内容 `trim()` 后存入 `Token.text`。未闭合则抛 `SqlTemplateException("第 N 行：#if 表达式括号未闭合")`。
4. **切分文本段**：`textStart` 记录当前纯文本起点，遇到指令时先把 `[textStart, start)` 切成一个文本 Token，再追加指令 Token。
5. **转义处理**：`\#` 产生一个字面 `#` 文本 Token，使用户可以输出 `#` 而不触发指令解析。
6. **结构校验**：用 `depth` 计数校验 `#if` 与 `#end` 配对；`#else/#elseif` 出现在 `depth == 0` 报"没有对应的 #if"；结尾 `depth > 0` 报"缺少 N 个 #end"。

`validate(template)` 只做 `lex()` 不渲染；`detectParams(template)` 在剥离注释后用正则 `#\{([A-Za-z0-9_]+)}` 扫描并按首次出现顺序去重。

### 3.3 表达式级词法分析：`DsqlExpression.Parser.parsePrimary()`

条件表达式的 token 切分**没有独立的 Lexer 类**，而是与语法分析揉在 `parsePrimary()` 中，边扫描边归约（单遍模式）：括号、`#{key}` 参数、单/双引号字符串（支持反斜杠转义）、十进制数字（转 `BigDecimal`）、`true/false/null` 字面量、裸标识符。这是轻量解析器的常见策略——语法足够简单时省去独立词法层，代码更短。

代价是职责边界模糊：例如 `>=` 与 `>` 的区分由 `DsqlOperatorEnum.comparisonSymbolsInMatchOrder()` 保证多字符优先匹配，这个"最长匹配"原则本属词法分析，这里放到了语法层的 `parseCompare()` 中。

---

## 4. 模板引擎（Template Engine）

`SqlTemplateEngine` 是渲染主控制器，核心是**分支选择 + 双版本输出**。

### 4.1 渲染主循环

`render(template, params)` 私有构造引擎实例（每次渲染全新、无状态复用），调用 `run(0)` 遍历 Token：

- 文本 Token → `appendTemplate(t.text)`；
- `#if` Token → `evalIfChain(i)` 整段消费掉 `#if...#end` 链，返回 `#end` 之后的下标；
- 落单的 `#else/#elseif/#end` 已在 `lex` 校验过，安全跳过。

### 4.2 条件链求值：`evalIfChain()`

这是模板引擎的核心算法，分三步：

1. **切分分支**：以嵌套深度 `depth` 区分同层分支与内层 `#if`，把每个分支头 Token 存入 `heads`，分支体 Token 区间 `[segStart, j)` 存入 `ranges`。遇到 `depth == 0` 的 `#end` 即整链结束。
2. **选择分支**：按序求值，`#else` 恒真，其余调用 `DsqlExpression.eval(h.text, valuesForEval())`。只认**第一个**命中分支 `taken`（符合 else-if 语义）。循环**不 break**——所有分支的条件都要求值一遍，以便完整记录 `ConditionDecision` 供前端展示"某分支为何被采用/跳过"。
3. **渲染与记录**：为每个分支写入 `ConditionDecision(line, type, expression, kept, reason)`，但**只递归渲染 `taken` 那段**，未命中分支的文本完全不进入输出。

示意（以 `#if(A) ... #elseif(B) ... #else ... #end` 为例，假设 A 不成立、B 成立）：

```
heads[0] #if(A)      → eval=false → kept=false → 跳过 ranges[0]
heads[1] #elseif(B)  → eval=true  → kept=true  → taken=1 → 渲染 ranges[1]
heads[2] #else       → 恒真但 taken 已有值 → kept=false → 跳过 ranges[2]
                                     ↓
                         decisions 记录 3 条明细返回前端
```

`ConditionDecision` 随 `CompileResp` 返回前端，支持"SQL 对照"视图把命中分支标绿、未命中分支标红删除线。

### 4.3 参数替换与双版本输出：`appendTemplate()`

对文本中的 `#{param}` 占位符，同时生成两版 SQL：

- **执行版 `execSql`**：替换为 `?` 占位符，按出现顺序把值追加进 `result.bindValues`。`LIST` 参数展开为多个 `?`（`?, ?, ...`，配合 `IN (...)`），空列表兜底为 `NULL` 防止 `IN ()` 语法错误。使用 `Matcher.quoteReplacement()` 防止值中的 `$` `\` 被当作正则组引用。
- **展示版 `displaySql`**：用 `literal()` 内联字面量——`null → NULL`、`List` 递归拼接、数字不加引号、其余单引号包裹且内部单引号翻倍转义。仅供人工核对，不参与执行。

两版共用同一段文本，仅替换方式不同，因此占位符顺序与 `bindValues` 顺序严格一致。

### 4.4 收尾清理：`SqlCleaner.clean()`

条件裁剪会留下语法残骸（如 `where and status = 1`、`a = 1 and`、`where or ...`）。`clean()` 在 `render()` 最后一步对两版 SQL 各跑一遍：

- **第一层（逐行）**：去掉行尾悬挂 `and/or`（`TRAILING`）；整行只有 `and/or` 的直接丢弃（`LONE`）；整行只有 `where` 的需经 `isDanglingWhere()` 判定——**仅 `FILTER (...)` 聚合过滤子句内的独立 WHERE 保留**，其余按残骸删除。`--` 注释行原样保留。同步用 `bracketDelta()` 维护括号深度，忽略单引号字符串与行内注释中的括号。
- **第二层（全文不动点）**：`do-while` 迭代执行 5 条正则替换至文本不再变化：重复连接词去重、`where and → where`、`(and → (`、连接词后接 `order by/group by/having/union/limit` 时去连接词、连接词后接 `,;)` 时去连接词。正则带 `(?i)` 且 `\s` 可跨行，故能修复跨行残骸。
- 最后压缩 3 个以上连续换行为 2 个并 `trim()`。

> `FILTER (WHERE ...)` 保护是后续修复：PG 聚合语法中 `FILTER (\nWHERE\n ...)` 的独立 WHERE 是合法语法，一刀切删除会触发 42601。

---

## 5. 递归下降解析器（DsqlExpression）

`DsqlExpression` 是受限条件表达式的解析器与求值器，服务于 `#if/#elseif` 的布尔判断。语法（优先级由低到高）：

```mermaid
flowchart TD
    P1["parseOr<br/>|| 逻辑或 · 最低优先级"] --> P2["parseAnd<br/>&& 逻辑与"]
    P2 --> P3["parseNot<br/>! 逻辑非"]
    P3 --> P4["parseCompare<br/>== != &gt; &lt; &gt;= &lt;="]
    P4 --> P5["parsePrimary<br/>( ) 字面量 #{param}"]
    P5 -.->|"遇到 ( 回调 parseOr 形成递归"| P1
```

### 5.1 递归下降的原理与五级函数职责

**递归下降（Recursive Descent）** 是一种自顶向下的语法分析方法：为每一级语法优先级写一个函数，函数之间逐级调用（"下降"）；遇到括号等嵌套结构时回到上层函数重新解析（"递归"）。

| 函数 | 负责的运算符 | 职责 |
|---|---|---|
| `parseOr` | `\|\|` 逻辑或 | 最外层，循环匹配 `\|\|`，把多个 `parseAnd` 结果连成 `Binary(OR)`；没有则原样返回下层结果 |
| `parseAnd` | `&&` 逻辑与 | 循环匹配 `&&`，连成 `Binary(AND)`；优先级高于 `\|\|`，故在更内层 |
| `parseNot` | `!` 逻辑非 | 见 `!` 则递归调用自身并包成 `Unary`，因此 `!!a` 也可处理 |
| `parseCompare` | `>= <= == != > <` | 按多字符优先顺序尝试匹配，避免 `>` 抢先匹配 `>=` |
| `parsePrimary` | `( )`、字面量、`#{param}`、裸词 | 下降终点兼递归入口：括号回调 `parseOr`；`#{p}` → `Param`；引号串/数字 → `Literal`；`true/false/null` → 对应字面量 |

- **"下降"实现优先级**：低优先级在外层先被调用，高优先级在内层后被调用，于是 `>` 比 `&&` 更早结合成子树，无需额外优先级表。
- **"递归"处理嵌套**：`parsePrimary()` 遇到 `(` 时回调 `parseOr`，从链顶重新解析，遇 `)` 返回。同一套函数因此能处理任意深度括号嵌套（如 `!(dept == 'HR' || (salary >= 10000 && level > 3))`）。

**必须区分两种顺序**：函数调用是根→叶（自顶向下展开），而节点对象创建是叶→根（自底向上归约）——`Param` 先 new 出来，`Binary(EQ)` 在子树返回后才 new，根节点最后诞生。这是编译原理中"分析树展开"与"语法树构建"的经典区别。

### 5.2 具体走查示例

以 `flag == 'Y' && amount > 100` 为例：

1. `parseOr → parseAnd → parseNot → parseCompare → parsePrimary`，一路下降到最底层。
2. `parsePrimary` 读到 `flag`（裸标识符）→ 产出 `Param("flag")`。
3. `parseCompare` 命中 `==` → 再降一层读 `'Y'` → `Literal` → 合成 `Binary(EQ, flag, 'Y')`。
4. 回到 `parseAnd` 命中 `&&` → 再走一遍下降链读 `amount > 100` → `Binary(GT, amount, 100)`。
5. `parseAnd` 合成 `Binary(AND, 左子树, 右子树)`；`parseOr` 无 `||` 直接返回。
6. 得到一棵语法树，交给 `Node.eval(params)` 求值。

### 5.3 解析树与节点类型

每个 `parseXxx` 返回 `Node` 接口对象（`Object eval(Map<String, Object> params)`），共四类实现：

```
Binary AND                      ← 根（内部节点，&&）
├─ Binary EQ                    ← 内部节点（==）
│  ├─ Param flag                ← 叶子：从 params map 取值
│  └─ Literal 'Y'               ← 叶子：恒定返回常量
└─ Binary GT                    ← 内部节点（>）
   ├─ Param amount
   └─ Literal 100
```

| 节点 | 类别 | 含义与求值行为 |
|---|---|---|
| `Binary` | 内部节点 | 持 `op` 与 `left`/`right`；`&&`/`\|\|` 短路布尔，比较用 `compare()` |
| `Unary` | 内部节点 | 一元非，`!toBool(child.eval())` |
| `Param` | 叶子 | 求值时从 `params` map 按 key 取值 |
| `Literal` | 叶子 | 恒定返回构造时保存的值 |

**求值示例**：设 `params = {flag:"Y", amount:250}`

1. 叶子先算：`flag → "Y"`，`'Y' → "Y"`，`amount → 250`，`100 → 100`。
2. `== 子树`：`"Y"` 与 `"Y"` 经 `compare()` 相等 → `true`。
3. `> 子树`：两者皆 `Number`，按 `BigDecimal` 比较，250 > 100 → `true`。
4. 根节点 `&&`：`true && true` → `true`。
5. 结果 `true` → `#if` 条件成立，对应 SQL 分支被保留。

求值由 `DsqlExpression.eval()` 触发，本质是**带短路的后序遍历（左子树 → 右子树 → 根）**：

- `&&`/`||` 依赖 Java 短路语义，`left` 为 false 时 `right.eval()` 根本不调用，整棵右子树被跳过；
- 比较运算两边都必须求值。`compare()` 规则：双方 null 相等、null 小于任何非 null；两边都是 `Number` 时按 `BigDecimal` 精确比较（避免浮点误差），否则按字符串字典序；
- 顶层结果经 `toBool()` 转布尔：null→false、Boolean 取自身、空串→false、BigDecimal 非 0→true、其余→true。

### 5.4 复杂示例：嵌套括号与短路裁剪

表达式：`!(dept == 'HR' || (salary >= 10000 && level > 3)) && status != null`

解析树（含 3 层括号、6 种运算符、两层递归）：

```
Binary AND                      ← 根（外层 &&）
├─ Unary NOT                    ← ! 作用于整个括号
│  └─ Binary OR                 ← ||
│     ├─ Binary EQ              ← ==
│     │  ├─ Param dept
│     │  └─ Literal 'HR'
│     └─ Binary AND             ← 内层 &&
│        ├─ Binary GE           ← >=
│        │  ├─ Param salary
│        │  └─ Literal 10000
│        └─ Binary GT           ← >
│           ├─ Param level
│           └─ Literal 3
└─ Binary NE                    ← !=
   ├─ Param status
   └─ Literal null
```

设 `params = {dept:"IT", salary:15000, level:5, status:"ACTIVE"}`，后序遍历求值：

```
 1. dept → "IT"                       2. 'HR' → "HR"
 3. == → compare("IT","HR") ≠ 0 → false
 4. salary → 15000                    5. 10000 → 10000
 6. >= → 15000 ≥ 10000 → true
 7. level → 5                         8. 3 → 3
 9. > → 5 > 3 → true
10. &&(内层) → true && true → true
11. || → false || true → true
12. ! → !true → false
13. &&(根) → 左子树已 false，短路 → false
```

**关键点**：第 13 步根节点是 `&&`，左子树算出 `false`，Java 短路使 `right.eval(params)` 根本不被调用——`status != null` 整棵子树被跳过。因此更精确的说法是"**带短路的后序遍历**"：逻辑子树遵循短路规则，比较子树必须两边都算。此外，字符串比较走 `compare()` 字典序（`dept == 'HR'` 返回 false 而非报错），数字比较走 `BigDecimal`（避免浮点误差）。

### 5.5 为什么要自己写解析器

不使用 Groovy/JS 等脚本引擎，而是手写受限递归下降解析器，是出于**安全与可控**：语法面被严格限定在运算符、字面量和参数名之内，无法调用方法、访问对象或执行任意语句，从根本上杜绝任意代码执行。代价是每支持一种新语法都要改解析器并明确其优先级。

### 5.6 与 LL(1) 的关系及替代方案

递归下降是 **LL(1) 文法的手写实现**：任意位置只前瞻一个 token 即可确定走哪条分支，无需回溯。这要求文法无左递归、无公共左因子，`DsqlExpression` 的文法天然满足。

但语法分析并非只有这一条路。完整谱系如下：

| 阵营 | 代表算法 | 核心机制 |
|---|---|---|
| 自顶向下 | 递归下降（手写 LL(1)）、LL 表驱动、PEG / Packrat | 从开始符展开，匹配输入串 |
| 自底向上 | LR 族（LR(0)/SLR/LALR(1)/LR(1)）、算符优先、yacc/bison | 移进-归约，把输入串归约成开始符 |
| 表达式专用 | Shunting-yard（双栈调度场）、Pratt / 优先级爬升 | 只处理运算符优先级，不追求完整文法 |
| 通用解析 | Earley、CYK、GLR（动态规划，最坏 O(n³)） | 能处理任意甚至歧义文法 |

针对 DSQL 这种"只有运算符优先级、无复杂语句结构"的场景，实用的替代方案只有两个：

| 方案 | 核心机制 | 优势 | 代价 |
|---|---|---|---|
| 递归下降（当前） | 每级优先级一个函数 | 结构直观、错误定位精确、AST 节点与优先级一一对应 | 加运算符需改动函数层级 |
| Pratt / 优先级爬升 | 每个运算符绑定绑定力 `(lbp/rbp)`，单函数 + 循环 | 扩展运算符只加一行绑定力，不动函数结构 | 优先级规则隐藏在数字里，可读性略低 |
| Shunting-yard | 操作数栈 + 运算符栈，中缀转后缀 | 不建 AST、一趟扫描、实现短小 | 难以记录分支决策信息，扩展新语法结构受限 |

> `DsqlOperatorEnum.group` 字段（1=比较、2=逻辑）实际上已隐含 Pratt 的绑定力思想。若未来运算符集合持续扩展（如新增 `in`、`between`），Pratt 的改动成本更低；当前语法固定、需完整 AST 支撑 `Node.eval()`，递归下降处于最优区间。Shunting-yard 不适合 DSQL，因为 `evalIfChain` 与 `ConditionDecision` 依赖树结构与决策记录。

### 5.7 对应数据结构与算法的核心章节

| 教材章节 | 层次 | 在本算法中的对应 |
|---|---|---|
| 树与二叉树 | 核心 | 表达式树就是二叉树；`Binary` 持 `left/right`，`Param/Literal` 是叶子，`Unary` 是一元节点 |
| 树的遍历 | 核心 | 后序遍历 = 求值顺序；前序近似调用展开顺序；中序遍历（补括号）可还原原式 |
| 递归 | 核心 | 递归基（`parsePrimary` 遇叶子）、递归关系（各层 `parseXxx` 互调）、展开与回归 |
| 栈 | 次要 | 递归用隐式函数调用栈；括号深度计数是栈思想的简化；对照逆波兰式用显式栈求值 |
| 串（字符串匹配） | 次要 | `lex` 词法阶段：`stripComments`、`regionMatchesWord` 词边界匹配 |
| 编译原理（延伸） | 超出教材范围 | 文法与 BNF、LL(1) 分析、词法/语法两阶段划分 |

### 5.8 能力构成与本科考试定位

**为什么说它"综合"**：四项本科基础能力叠加，每项单独看都不难，组合成完整解析器才形成综合考验。

| 能力维度 | 具体要求 | 在本代码中的体现 |
|---|---|---|
| ① 形式化文法 | 把优先级写成文法层级；识别 LL(1) 条件（无左递归、无公共左因子），否则会无限递归或需回溯 | 五级 `parseXxx` 对应五级文法；`?` 单前瞻即可决定分支 |
| ② 递归思维 | 递归基、递归关系、调用栈展开与回归；理解"调用根→叶、创建叶→根"的反向过程 | `parsePrimary` 遇叶子即递归基，遇 `(` 回调 `parseOr` |
| ③ 树结构 | 链式存储建 AST；后序遍历求值、短路裁剪、数值精确比较 | `Node` 接口与四个实现类，`Binary.eval()` 后序求值 |
| ④ 词法与工程约束 | 最长匹配、词边界、注释剥离；限定语法面防代码注入，错误定位到行 | `comparisonSymbolsInMatchOrder()`、`regionMatchesWord()`、`SqlTemplateException` 带行号 |

> **难度定性**：综合度高、单项技巧难度中等。它考的是"把多章知识串成一条完整流水线"的能力，而非某一种高深算法（如动态规划、图论）。真正容易出错的是细节：`>=` 必须先于 `>` 匹配、括号回调要回到链顶、节点创建顺序与调用顺序相反、短路求值不能误算右子树。

**本科考试中的难度阶梯**——递归下降是标准核心题（中档），但并非最难：

```
第 1 档 · 基础
  正规式 ↔ NFA/DFA 转换与最小化、Chomsky 文法分类、词法分析器手写
        ↓
第 2 档 · 核心中档  ← 递归下降在这里
  消除左递归、提取公共左因子、FIRST/FOLLOW 集、LL(1) 判别、
  给定表达式文法手写递归下降分析程序
  典型题：给 E → E+T | T 等文法，写出各 parseXxx 函数并画语法树
        ↓
第 3 档 · 较难
  LL(1) 预测分析表构造、SLR(1)/LALR(1)/LR(1) 项目集与移进-归约冲突解决
        ↓
第 4 档 · 更难（部分院校/考研）
  语义分析与符号表、中间代码（四元式/三地址码）、代码优化、目标代码生成与寄存器分配
```

- **编译原理课**：「给定算术/布尔表达式文法，手写递归下降分析程序」是期末与考研高频题，通常 15～20 分；同档还有消除左递归、FIRST/FOLLOW、LL(1) 判别，更难的是预测分析表与 LR 族分析器。
- **数据结构与算法课**：一般不直接考"递归下降解析器"这个完整名词，但会考其组成部件——表达式求值（栈或递归）、二叉树遍历、递归算法设计。

**对照本模块代码规模**：`DsqlExpression.Parser` 约 100 行（5 个 `parseXxx` + `match`/`ws`），四个 `Node` 实现约 90 行，合计约 190 行有效代码——大致相当于本科编译原理一道 15～20 分大题或一次中等编程作业。实际阅读时之所以感觉吃力，是因为它与模板引擎、参数绑定、SQL 护栏、Anyline 双库适配串成了完整工程链路，而非解析器本身超出本科难度。

---

## 6. 语义层：类型系统与 SQL 护栏

### 6.1 参数标准化：`DsqlParamBinder`

在渲染之前，把前端原始参数按 `ComDsqlParamEntity.paramType` 转成规范 Java 类型：

| 类型 | 标准化结果 | 说明 |
|---|---|---|
| `LIST` | `List<String>` | 接受数组或逗号分隔串，逐项 trim 去空；全空视为空值 |
| `NUM` | `BigDecimal` | 去除千分位逗号；非法抛 `SqlTemplateException` |
| `TIME` | `java.sql.Timestamp` | 支持 10/13 位 Unix 时间戳、ISO 日期时间、纯日期（补 00:00:00）、纯时间（补 1970-01-01） |
| `TEXT` | trim 后的 String | 默认类型 |

必填参数为空直接报错；**空值统一绑定为空字符串 `""`，不从 map 剔除**——条件是否生效完全由 `#if` 显式控制，引擎不做"留空自动移除条件"的隐式行为。

`TIME` 转 `Timestamp` 是为兼容 Kingbase/PostgreSQL：MySQL 会对 `timestamp >= '2020-01-01'` 做隐式转换，而 PG 强类型下报 `SQLState 42883 (operator does not exist)`。

### 6.2 安全护栏：`DsqlSqlGuard`

`check(execSql)` 做白名单式约束：

1. 剥离注释（避免 `-- insert ...` 误触发黑名单）；
2. 去掉结尾分号，正文中若仍含 `;` 则拒绝（只允许单条 SQL）；
3. 语句头必须匹配 `^\s*(select|with)\b`（忽略大小写）；
4. 命中 15 个危险关键字黑名单（`insert/update/delete/merge/drop/alter/create/truncate/grant/revoke/call/into outfile/load_file/copy/dblink`）则拒绝，匹配使用 `\b` 整词边界 + `Pattern.quote` 预编译，避免 `updated_at` 误判。

---

## 7. 执行侧适配（ComDsqlQueryAggregate）

渲染产物进入数据库前还有四层适配，均为解决 Anyline 8.7.3 与 MySQL/Kingbase 双库兼容问题：

1. **全局占位符开关**：静态块设置 `ConfigTable.IS_ENABLE_PLACEHOLDER_REGEX_EXT = false`。Anyline 的 `:KEY/::KEY` 扩展正则会把 PG 的 `::type` 强转误判为命名占位符，吞掉 `?` 的 `VAR_TYPE_INDEX`，报 22023。按次 `cs.IS_ENABLE_PLACEHOLDER_REGEX_EXT(false)` 无效（`DefaultTextPrepare` 构建阶段读全局 `ConfigTable`），故必须启动期全局关闭。
2. **`inlineTypedLiterals()`**：Anyline 对 `cs.params` 的值做 `(String)` 强转，传 `BigDecimal/Timestamp` 会 `ClassCastException`；而把数值/时间转成 String 绑定在 PG 下又报 42883。折中方案：已由 `DsqlParamBinder` 严格校验的 `NUM/TIME` 直接内联为 SQL 字面量，`TEXT/LIST` 仍保留 `?` 走绑定。扫描时跳过单引号字符串内的 `?`。
3. **自管分页与计数**：禁用 Anyline `cs.page()`（末尾分号→42601、CTE+聚合列→42703）与 `autoCount()`（SELECT 占位符/CTE 生成非法计数 SQL）；且**不可调用 `cs.autoCount(false)`**，否则 `DefaultConfigStore.autoCount()` 在 `navi==null` 时创建 `DefaultPageNavi(1,10)`，覆盖自管分页导致恒定只返回前 10 行。改用 `wrapPage()` 派生表 + `LIMIT/OFFSET`，计数用 `SELECT COUNT(*) AS CNT FROM (<剥离顶层 ORDER BY 的渲染 SQL>) F` 与同一组绑定值执行。`stripOrderBy()` 用字符掩码忽略引号内与括号内的 `ORDER BY`。
4. **异常下沉**：`rootSqlMessage()` 遍历异常链找最深 `SQLException`，输出真实 `SQLState + message`（如 42P01 缺表），避免 Spring 笼统报 `bad SQL grammar`。

---

## 8. 端到端示例

模板：

```sql
SELECT id, name FROM com_user
WHERE 1 = 1
#if(#{keyword} != '')
  AND (name LIKE CONCAT('%', #{keyword}, '%') OR code = #{keyword})
#end
#if(#{status} == 'ACTIVE')
  AND status = #{status}
#elseif(#{status} == 'DISABLED')
  AND status = '0'
#end
#if(#{idList} != '')
  AND id IN (#{idList})
#end
ORDER BY id
```

参数：`{keyword: "张", status: "ACTIVE", idList: [1, 2, 3]}`

1. `DsqlParamBinder.bind`：`keyword → "张"`（TEXT）、`status → "ACTIVE"`（TEXT）、`idList → ["1","2","3"]`（LIST）。
2. `lex`：切出 3 个 `#if` / 1 个 `#elseif` 指令 Token 及若干文本 Token，校验 `#if/#end` 配对通过。
3. `evalIfChain` 逐个求值：
   - `#if(#{keyword} != '')`：AST 为 `Binary(NE, Param(keyword), Literal(''))`，后序求值 `"张" != ""` → true，保留第一分支；
   - `#if(#{status} == 'ACTIVE')` → true，`#elseif` 分支跳过（记录 `kept=false` 决策）；
   - `#if(#{idList} != '')`：`["1","2","3"]` 非空 → true。
4. `appendTemplate`：`#{keyword}` 出现 2 次 → 2 个 `?`；`#{status}` → 1 个 `?`；`#{idList}` 展开为 3 个 `?`。`bindValues = ["张", "张", "ACTIVE", "1", "2", "3"]`。
5. `SqlCleaner.clean`：本例无残骸，原样输出。
6. `DsqlSqlGuard.check`：语句头 `SELECT`、单语句、无黑名单关键字 → 通过。
7. `inlineTypedLiterals`：全为 String，全部保留 `?`，`bindValues` 不变。
8. `wrapPage` 包装后交 Anyline 执行；`needTotal=true` 时再执行 COUNT 查询。

---

## 9. 核心源文件索引

| 文件 | 职责 |
|---|---|
| `component/dsql/SqlTemplateEngine.java` | 模板引擎：`lex` 词法分析、`run`/`evalIfChain` 分支选择、`appendTemplate` 双版本渲染 |
| `component/dsql/DsqlExpression.java` | 条件表达式递归下降解析器（`Parser`）、AST 节点（`Node`/`Literal`/`Param`/`Unary`/`Binary`）、后序求值 |
| `component/dsql/DsqlParamBinder.java` | 参数类型标准化、必填校验、`parseTime` 多格式兼容 |
| `component/dsql/SqlCleaner.java` | 两层 SQL 残骸清理、`FILTER (WHERE ...)` 保护 |
| `component/dsql/DsqlSqlGuard.java` | 只读单语句 + 危险语法黑名单 |
| `component/dsql/SqlTemplateException.java` | 模块统一运行时异常 |
| `config/enums/dsql/DsqlConditionTypeEnum.java` | 指令关键字 `if/elseif/else/end` |
| `config/enums/dsql/DsqlOperatorEnum.java` | 运算符符号与比较符匹配顺序 |
| `config/enums/dsql/DsqlParamTypeEnum.java` | 参数类型 `TEXT/NUM/TIME/LIST` |
| `config/enums/dsql/DsqlConstants.java` | 字面量、只读语句头、分页默认值与上限 |
| `aggregate/dsql/ComDsqlQueryAggregate.java` | 编译/执行入口、`RenderContext`、Anyline 适配、分页计数 |
| `aggregate/dsql/ComDsqlSqlAggregate.java` | 保存时模板校验 + `sqlByCode` |
| `aggregate/dsql/ComDsqlParamAggregate.java` | 参数定义读取与批量保存 |
