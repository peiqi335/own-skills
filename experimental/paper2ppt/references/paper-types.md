# 按论文贡献选择论证路线

先看原文问题与论证。完整精读覆盖全文及所给补充材料，限时汇报按主线选材，局部答疑只回查相关内容。以下类型帮助选择解释字段和候选顺序。若原文逻辑清晰则沿用，需要重排时交代依据。已获直接制作授权时自行完成选材。

用一句话概括作者的主张，再看哪份证据决定这句话的强弱。有两类同等重要的贡献时分开处理。例如资源论文同时比较算法时，先交代资源的覆盖、标注与分割，再核对基线和测试集泄漏。短时汇报只展开与主问题相关的路线，其他贡献写明去向。以下各行都是候选顺序。

| 研究类型 | 先交代什么 | 结论前必须查明 |
|---|---|---|
| 发现与机制 | 现象、竞争解释和关键观察 | 干预、独立支持和假说各自能支持的范围。相关性不能直接画成因果链 |
| 临床、群体和干预 | 研究设计、纳入人群、随访与主要终点 | 对照、效应大小和不确定性，预设与探索性分析的区别 |
| 方法、算法和工具 | 输入任务、现有基线及新方法解决的瓶颈 | 同一评测条件下的表现、外部验证、失败案例和运行代价 |
| 资源、数据集和基准 | 数据从哪里来、覆盖范围和缺失模式 | 资源可用性与基于资源的推论分别核对。比较排名时说明切分与评价指标 |
| 材料、物理和工程 | 使用条件、性能约束和设计权衡 | 量纲、归一化和比较条件是否一致。区分实测、模拟和拟合 |
| 综述、观点和系统评价 | 选文范围、证据层级及主要分歧 | 系统评价查纳入、偏倚及异质性，叙述性综述区分引文和作者立场 |

## Discovery and mechanism

**Arc:** unresolved phenomenon -> question or hypothesis -> experimental system -> primary observation -> perturbation or causal evidence -> orthogonal validation -> bounded mechanism -> implications and open questions.

**Evidence checks:**

- Distinguish association from causal perturbation.
- Preserve controls, conditions, timing, dose, scale bars, and statistical qualifiers.
- Verify that each mechanistic arrow is directly supported; identify author models and your textual synthesis; use only original paper figures, never draw new mechanistic arrows.
- Avoid presenting a summary model as measured evidence.

## Clinical, population, and intervention studies

**Arc:** clinical or population need -> study question -> design and population -> exposure or intervention -> primary endpoint -> effect and uncertainty -> safety or secondary outcomes -> bias and generalizability -> implications.

**Evidence checks:**

- Verify study design, recruitment, inclusion criteria, sample sizes, comparator, endpoint definitions, and follow-up.
- Report effect size with confidence intervals or uncertainty, not significance alone.
- Separate prespecified, subgroup, exploratory, and observational findings.
- Avoid causal language when the design supports association only.

## Methods, AI, and tools

**Arc:** task and bottleneck -> proposed method -> inputs and workflow -> evaluation design -> main benchmark -> robustness or ablation -> failure analysis -> practical value and limits.

**Evidence checks:**

- Verify datasets, splits, baselines, metrics, leakage controls, and external validation.
- Compare like with like and retain uncertainty or repeated-run information.
- Distinguish architecture description from demonstrated advantage.
- Show failure modes, resource costs, and operating assumptions when reported.

## Resources, datasets, omics, and benchmarks

**Arc:** unmet resource need -> collection or cohort -> generation and quality control -> organization or atlas -> validation -> access and reuse -> coverage, bias, and limitations.

**Evidence checks:**

- Verify sample provenance, scale, modalities, processing, QC, annotation, and access conditions.
- Distinguish resource construction from discoveries made with the resource.
- Preserve batch, coverage, missingness, and representativeness caveats.
- Explain benchmark tasks and evaluation boundaries before ranking methods.

## Materials, chemistry, physics, and engineering

**Arc:** performance or scientific constraint -> design principle -> synthesis, fabrication, or setup -> characterization -> primary performance -> comparison and trade-offs -> mechanism or model -> durability, scalability, and limits.

**Evidence checks:**

- Preserve operating conditions, units, normalization, uncertainty, and reference baselines.
- Verify that cross-paper comparisons use compatible protocols and definitions.
- Separate measured behavior, fitted models, simulations, and proposed mechanisms.
- Include stability, repeatability, manufacturability, or scale limits when central to the claim.

## Reviews, perspectives, and systematic reviews

**Arc:** field question -> scope and selection method -> evidence landscape -> areas of agreement -> contradictions or gaps -> organizing framework -> implications and research agenda.

**Evidence checks:**

- For systematic reviews, verify search scope, eligibility, study count, bias assessment, synthesis method, and heterogeneity.
- For narrative reviews or perspectives, distinguish cited evidence from author opinion.
- Avoid turning a conceptual taxonomy into empirical proof.
- Preserve uncertainty, disagreement, and publication or selection bias.

## Final selection check

Before committing to an arc, state the paper's primary contribution in one sentence and name the evidence that establishes it. If the sentence describes a method but the decisive evidence is a clinical endpoint, or describes a mechanism but only correlations are available, revise the classification or narrow the claim. Adapt slide allocation to the available evidence rather than padding every route to the same length.
