# pcc-eval-toolkit

[English](README.md) | 简体中文

[![selftest](https://github.com/Tianhao1314/pcc-eval-toolkit/actions/workflows/test.yml/badge.svg)](https://github.com/Tianhao1314/pcc-eval-toolkit/actions/workflows/test.yml)

**面向压缩研究的"诚实"率失真评测工具箱:带硬性有效性门槛的 Bjontegaard(BD)指标、可辩护的单点对比度量、论文级 RD 对比图。**

这套工具产生于一次学习型点云属性编码器的复现工作。过程中我反复需要三样常见代码片段给不了的东西:数据不足时**拒绝**输出的 BD 数字、把定率模型(每个序列只有一个工作点)与完整曲线进行合法对比的方法、以及每条图例自带"判决"的对比图。

![demo](examples/demo_rd.png)

## 为什么用硬门槛而不是"优雅降级"

BD-rate 的定义是在两条插值曲线的**共同质量区间**上对码率差做积分平均。有两种失败模式会安静地产出看似合理的垃圾数字:

1. **点数不足。**用 2-3 个点拟合三次曲线是猜测,不是曲线。本工具要求每侧 ≥ 4 个点——否则返回 `GateFailure("test has 1 points, need >= 4")`,并原样打印进图例;
2. **质量区间无重叠。**测试编码器与锚的质量范围不相交时,任何数字都需要外推。直接拒绝。

单点度量遵循同样的哲学:`matched_quality_ratio` **只在参考曲线上插值**(不对被测编码器的曲线形状做任何假设),测试点超出参考范围即拒绝。它回答的是"在这个质量点上多花/少花百分之几的码率"——这是关于单一质量水平的陈述,**绝不能冒充 BD-rate**。

## 快速开始

```bash
pip install -e .
python -m pcc_eval.selftest       # 解析解自检套件——必须打印 SELFTEST PASS
python examples/demo.py           # 用合成数据渲染上面的示例图
```

## 内容一览

| 模块 | 功能 |
|---|---|
| `pcc_eval.bdrate` | BD-rate 与 BD-quality,(质量, log 码率)平面 Akima 插值,门槛校验 |
| `pcc_eval.matched` | 定率单点的同质量码率比(仅插值,禁止外推) |
| `pcc_eval.plot` | 多面板 RD 叠图:逐序列 + 平均,图例内嵌 BD 判决(或拒绝原因) |
| `pcc_eval.selftest` | 解析解自检:恒等曲线 → 精确 0.00%,码率 ×1.1 → 精确 +10%,门槛拒绝验证 |

## 这套工具所固化的实践

- **先自校准,再测量。**anchor-vs-anchor 必须精确等于 0.00%——自检把这变成一条命令的证明,并且应该跑在 CI 里(本仓库如此);
- **被拒绝的度量也是结果。**点数表和拒绝原因告诉你*还缺哪些实验*——在某序列旁边打印 `pts=1, need >= 4` 是路线图,不是报错;
- **单点对比允许存在,但必须贴标签。**定率学习编码器很常见;不做斜率假设也能诚实地把它们与曲线对比——前提是这个度量永远不伪装成 BD-rate。

## 许可

MIT
