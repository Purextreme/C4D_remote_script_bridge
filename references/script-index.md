# C4D 脚本用途与副作用

先按任务确认读写范围。连接检查只用版本探针。示例代码可供参考，执行前核对目标文档。创建、清理、切换和删除都要按写操作处理。

| 脚本 | 实际行为 |
|---|---|
| [probe_c4d_version.py](../scripts/c4d/probe_c4d_version.py) | 只读，版本信息在 `stdout`。用法见[版本探针](setup.md)。 |
| [test_create_cube.py](../scripts/c4d/test_create_cube.py) | 在活动文档新增 `Remote_Test_Cube`。重复调用会继续创建。 |
| [create_verified_cheatsheet_demo.py](../scripts/c4d/create_verified_cheatsheet_demo.py) | 创建对象、层级、材质、标签和图层，并改变选择。 |
| [create_remote_demo_scene.py](../scripts/c4d/create_remote_demo_scene.py) | **先删除**现有 `Remote_Demo_` 前缀对象和材质，再建场景并切换相机。只用独立测试工程。 |
| [delete_selected_objects.py](../scripts/c4d/delete_selected_objects.py) | **删除当前选择**。只在删除范围明确、当场复核选择和子级影响后使用。 |
| [verify_bridge_v2_cloner_bake.py](c4d_sdk_knowledge/verify_scripts/verify_bridge_v2_cloner_bake.py) | 在临时文档回归 3 帧 Cloner 烘焙，检查原文档。涉及临时写入，不能标为只读。 |
| [test_send_to_c4d.py](../tests/test_send_to_c4d.py) | 离线客户端测试，覆盖保护请求、命令行选项和 Windows Unicode 输出。 |
| [run_product_suite.py](../tests/run_product_suite.py) | C4D 实机套件。只按[产品测试方案](product_test_plan.md)在独立测试工程运行。 |

## 复用可信的本地模块

桥接只发送源代码。脚本目录不会自动进入 `sys.path`，也没有 `__file__`。确有需要时在任务脚本中显式传递 C4D 进程可读的可信模块绝对路径。加载会执行模块顶层代码，先核对副作用。共享代码中不要硬编码个人路径。

```python
import importlib.util
import os

def load_helper(path):
    if not os.path.isabs(path) or not os.path.isfile(path):
        raise ValueError("Expected an absolute helper file path")
    spec = importlib.util.spec_from_file_location("task_helper", path)
    if spec is None or spec.loader is None:
        raise ImportError("Helper loader unavailable")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module
```

这是辅助函数。把调用放进任务逻辑并在顶层运行入口，不能只依赖 `if __name__ == "__main__"`。
