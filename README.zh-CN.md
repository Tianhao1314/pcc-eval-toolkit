# 压缩实验的率失真评测工具

[English](README.md) · [简体中文](README.zh-CN.md) · [![selftest](https://github.com/Tianhao1314/pcc-eval-toolkit/actions/workflows/test.yml/badge.svg)](https://github.com/Tianhao1314/pcc-eval-toolkit/actions/workflows/test.yml)

我开发 **pcc-eval-toolkit** 是为了处理编解码器评测中的一个常见问题。当一个模型只有单个工作点，另一个模型给出完整的率失真曲线时，可以比较哪些指标？

| 可用数据 | 报告内容 | 实现 |
| --- | --- | --- |
| 两条曲线存在共同质量区间 | 共同区间上的 BD-rate | [bdrate.py](pcc_eval/bdrate.py) |
| 单个工作点落在参考曲线的质量范围内 | 该质量下的码率差异 | [matched.py](pcc_eval/matched.py) |
| BD-rate 的工作点不足或质量区间无交集 | 无法比较的原因 | [解析测试](pcc_eval/selftest.py) |

![合成数据的率失真曲线与指标有效性检查](examples/demo_rd.png)

## 运行合成数据示例

```bash
python -m pip install -e .
python -m pcc_eval.selftest
python examples/demo.py
```

[演示程序](examples/demo.py) 生成三组合成序列并绘制上图。自检覆盖具有解析解的算例和故意引入错误的简易编解码器。

## 两条曲线与单个工作点的比较

```python
from pcc_eval.bdrate import bd_rate
from pcc_eval.matched import matched_quality_ratio

rate = [0.1, 0.2, 0.4, 0.8]
psnr = [31, 33, 35, 37]
curve = bd_rate(rate, psnr, [r * 1.1 for r in rate], psnr)
point = matched_quality_ratio(rate, psnr, test_point=(0.18, 33))
print(f"{curve.value:+.1f}%")          # +10.0%
print(f"{point.ratio_percent:+.1f}%")  # -10.0%
assert not bd_rate(rate, psnr, [0.18], [33]).ok
```

第一项比较把四个工作点的码率同时提高 10%，重建质量保持不变。第二项只比较 33 dB 处的码率，参考值是每点 0.20 比特，测试值是每点 0.18 比特。因此节省 10% 的结论只适用于这一质量。

默认设置要求每条曲线至少有四个工作点，且共同质量区间的长度大于零。BD-rate 使用 Akima 插值，单点比较只在参考曲线上插值，超出范围时返回原因。[绘图模块](pcc_eval/plot.py) 会把无法计算指标的原因标在图例中。

## 编解码一致性

[往返测试模块](pcc_eval/roundtrip.py) 检查编解码确定性、重建精度、重编码码流一致性及不同实现的输出。失败时可定位首个差异字节或点。

对于有损编码，可设置 `lossless=False` 并给出正的 `atol` 检查重建误差。未指定容差时跳过精度检查。测试仍会比较再次编码后的码流。部分有损编码器在第二次编码时可能合理地改变码流，应按照目标系统的设计要求逐项解读结果。

## 许可

[MIT](LICENSE)
