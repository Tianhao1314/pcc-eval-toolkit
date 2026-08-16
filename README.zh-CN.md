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
| `pcc_eval.roundtrip` | 与编解码器无关的往返 / 确定性 / 比特级一致性检查;失败时报出第一个不一致的字节偏移或点索引 |
| `pcc_eval.selftest` | 解析解自检:恒等曲线 → 精确 0.00%,码率 ×1.1 → 精确 +10%,门槛拒绝验证,以及每项往返检查各自对准一个专为击穿它而造的玩具编解码器 |

## 出数之前:这个编解码器自洽吗

一个连自己码流都复现不出来的编解码器,它的 RD 点不算结果。
`pcc_eval.roundtrip` 接收一对 `encode` / `decode` 可调用对象,先把必须成立的事查掉:

```python
from pcc_eval.roundtrip import verify_roundtrip

report = verify_roundtrip(encode, decode, cloud)   # encode(cloud)->bytes, decode(bytes)->cloud
assert report.ok, report.summary()
```

| 检查项 | 必须成立的事 |
|---|---|
| `encoder_determinism` | 同一份点云编码两次,码流逐字节一致 |
| `decoder_determinism` | 同一条码流解码两次,点云一致 |
| `reencode_bit_exactness` | `encode(decode(bits)) == bits`,逐字节 |
| `reconstruction_fidelity` | 重建与输入一致:精确,或落在你声明的容差内 |
| `context_agreement` | 你提供的两个编码器(CPU 与 GPU、两个种子、两个构建)产出同一条码流 |

三点与 BD 门槛同一套哲学:

- **`reencode_bit_exactness` 对有损编解码器同样适用。**重建允许与输入不同,
  但拿重建再编一次**不允许**改变码流。一旦改变,说明编解码两端对内部状态的理解不一致,
  在长序列上只会越漂越远;
- **没有声明,就不做检查。**有损编解码器若未给出容差,`reconstruction_fidelity`
  会被**跳过**,而不是悄悄判过;
- **失败必须带位置。**只回一个真假,等于告诉你「有 bug」——这你本来就知道:

```
toy codec: FAIL (300 points, 3361 bytes)
  PASS encoder_determinism: 3 encodes agreed, 3361 bytes
  PASS decoder_determinism: 3 decodes agreed
  FAIL reencode_bit_exactness [at 18]: re-encoded stream differs at byte 18
      original:   45 98 09 d8 8f 65 16 c6  (from offset 14)
      re-encoded: 45 98 09 d8 97 63 16 c6  (from offset 14)
  FAIL reconstruction_fidelity [at 137]: geometry differs at point 137: [900, 993, 734] vs [900, 994, 734]
```

最值得记住的一种情况:某个编解码器的头部带了一个解码端会丢掉的字段,
于是它**每一个点都重建正确**,码流却复现不出来。只比点云的测试会判它「正确」。
自检里就放了这样一个编解码器,外加一个带未播种随机数的、一个会丢掉某一个点的、
以及一个量化器——每一个都对准它要击穿的那项检查。
因为一套连「专门写来骗过它的编解码器」都抓不住的验证工具,只是装饰。

## 这套工具所固化的实践

- **先自校准,再测量。**anchor-vs-anchor 必须精确等于 0.00%——自检把这变成一条命令的证明,并且应该跑在 CI 里(本仓库如此);
- **被拒绝的度量也是结果。**点数表和拒绝原因告诉你*还缺哪些实验*——在某序列旁边打印 `pts=1, need >= 4` 是路线图,不是报错;
- **自洽先于准确。**确定性与比特级往返都很便宜,却是下游每一个数字的前提;但把它们建立起来**不等于**符合某项标准的一致性(conformance),本仓库不作此声称;
- **单点对比允许存在,但必须贴标签。**定率学习编码器很常见;不做斜率假设也能诚实地把它们与曲线对比——前提是这个度量永远不伪装成 BD-rate。

## 许可

MIT
