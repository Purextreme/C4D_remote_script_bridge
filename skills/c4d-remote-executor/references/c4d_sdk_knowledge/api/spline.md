# 样条对象

> 来源：`c4d.SplineObject` / Spline 对象参数
> 文档：
> - https://developers.maxon.net/docs/py/2024_4_0a/modules/c4d/C4DAtom/GeListNode/BaseList2D/BaseObject/PointObject/SplineObject/index.html
> - https://developers.maxon.net/docs/py/2024_4_0a/classic_resource/object/ospline.html

## 创建闭合样条

新建 `SplineObject` 后先创建一个 segment，再写入点数据。`SetSegment(..., True)` 虽然会将该 segment 标记为闭合，但不会同步 Attribute Manager 中的 **Close Spline** 参数，也不会使 `IsClosed()` 返回 `True`。

要创建真正闭合的单段样条，必须显式设置 `c4d.SPLINEOBJECT_CLOSED`：

```python
spline = c4d.SplineObject(len(points), c4d.SPLINETYPE_BEZIER)
spline.ResizeObject(len(points), 1)
spline.SetAllPoints(points)
spline.SetSegment(0, len(points), True)
spline[c4d.SPLINEOBJECT_CLOSED] = True
spline.Message(c4d.MSG_UPDATE)

assert spline.IsClosed()
```

- `SplineObject.ResizeObject(point_count, 1)`：创建可供 `SetSegment(0, ...)` 写入的单个 segment；未创建时调用 `SetSegment(0, ...)` 会抛出 `IndexError: segment index out of range`。
- `SplineObject.SetSegment(0, point_count, True)`：设置 segment 的点数及 segment 闭合数据。
- `spline[c4d.SPLINEOBJECT_CLOSED] = True`：设置对象的 **Close Spline** 参数。
- `SplineObject.IsClosed()`：验证对象级闭合状态。

**实测**：C4D 2024.5.1。仅调用 `SetSegment(0, 4, True)` 时，`GetSegment(0)["closed"]` 为 `True`，但 `SPLINEOBJECT_CLOSED` 为 `0` 且 `IsClosed()` 为 `False`；显式设置对象参数后，三者均为闭合状态。

**验证脚本**：`verify_scripts/verify_spline_closure.py`
