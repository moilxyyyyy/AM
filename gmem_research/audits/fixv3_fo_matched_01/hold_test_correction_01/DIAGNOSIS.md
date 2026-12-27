# HOLD_TEST 诊断

CODE `b36e01daf68f86ad00e1eef9e27ed7e744b38589` 提交后，`test_t10_first_string_and_overlap` 失败。`first('["keep"]')` 返回 `keep`，测试却要求 `per_source` 的 `values[0]` 为空。按评分定义，可读首串留在 `values`，命中未删除旧值后只在 `clean` 中置空。

原 HOLD_TEST 状态摘要为 `8ad93a688061a8ea54172e6e4e8a08bb0055d1b6f180d24e16eb99a25267725d`。失败 XML 摘要为 `98e93d0d6ac992b94acde5f8187a1e2c292ba35e883d91d03fd5b7a668a2ff3b`。冻结尚未发生。

授权后只修正该断言，并在训练终点补记 PEFT 规范摘要，避免推理把训练空间摘要误当成挂载摘要。C 阶段产物不重算。
