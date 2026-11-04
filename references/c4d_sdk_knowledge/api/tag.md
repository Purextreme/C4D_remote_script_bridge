# Tag / TextureTag 操作

> 来源：`c4d.TextureTag` / `c4d.BaseTag`
> 文档：https://developers.maxon.net/docs/py/2024_4_0a/modules/c4d/C4DAtom/GeListNode/BaseList2D/BaseTag/

## c4d.TextureTag()

- **用途**：创建 Texture Tag
- **写法**：
```python
tag = c4d.TextureTag()
tag.SetMaterial(mat)
obj.InsertTag(tag)
```
- **来源**：https://developers.maxon.net/docs/py/2024_4_0a/modules/c4d/C4DAtom/GeListNode/BaseList2D/BaseTag/TextureTag/index.html

## tag.SetMaterial(mat) / tag.GetMaterial()

- **用途**：设置/获取 Texture Tag 关联的材质
- **写法**：
```python
tag.SetMaterial(mat)
current_mat = tag.GetMaterial()
```
- **来源**：https://developers.maxon.net/docs/py/2024_4_0a/modules/c4d/C4DAtom/GeListNode/BaseList2D/BaseTag/TextureTag/index.html#TextureTag.SetMaterial

### 清除材质引用

在 C4D 2024.5.1 中，`tag.SetMaterial(None)` 会抛出 `TypeError`。用 `tag[c4d.TEXTURETAG_MATERIAL] = None` 清除，并通过 `tag.GetMaterial() is None` 验证。需要恢复时，保存原材质引用并调用 `tag.SetMaterial(material)`。

## tag.SetPos(v) / tag.GetPos()

- **用途**：设置/获取贴图投影位置
- **写法**：`tag.SetPos(c4d.Vector(0, 0, 0))`
- **来源**：https://developers.maxon.net/docs/py/2024_4_0a/modules/c4d/C4DAtom/GeListNode/BaseList2D/BaseTag/TextureTag/index.html#TextureTag.SetPos

## tag.SetScale(v) / tag.GetScale()

- **用途**：设置/获取贴图投影缩放
- **写法**：`tag.SetScale(c4d.Vector(1, 1, 1))`
- **来源**：https://developers.maxon.net/docs/py/2024_4_0a/modules/c4d/C4DAtom/GeListNode/BaseList2D/BaseTag/TextureTag/index.html#TextureTag.SetScale

## tag.SetRot(v) / tag.GetRot()

- **用途**：设置/获取贴图投影旋转
- **写法**：`tag.SetRot(c4d.Vector(0, 0, 0))`
- **来源**：https://developers.maxon.net/docs/py/2024_4_0a/modules/c4d/C4DAtom/GeListNode/BaseList2D/BaseTag/TextureTag/index.html#TextureTag.SetRot

## obj.MakeTag(tagtype)

- **用途**：创建并插入 Tag（便捷方法）
- **写法**：`tag = obj.MakeTag(c4d.Ttexture)`
- **状态**：`c4d.Ttexture` verified in C4D 2024.5.1

## c4d.BaseTag(type)

- **用途**：按类型创建 Tag
- **写法**：
```python
tex_tag = c4d.BaseTag(c4d.Ttexture)
phong_tag = c4d.BaseTag(c4d.Tphong)
```
- **状态**：`c4d.Ttexture` / `c4d.Tphong` verified in C4D 2024.5.1

## obj.GetTag(type) / obj.GetFirstTag() / obj.GetTags()

- **用途**：获取对象上的 Tag
- **写法**：
```python
tex_tag = obj.GetTag(c4d.Ttexture)
first_tag = obj.GetFirstTag()
all_tags = obj.GetTags()
```

## obj.InsertTag(tag)

- **用途**：将已创建的 Tag 插入对象
- **写法**：`obj.InsertTag(tag)`

## VertexColorTag 的多边形角点存储

在 C4D 2024.5.1 中，对未挂载的标签调用 `SetPerPointMode(False)` 返回 `False`。先挂载到 `PolygonObject`，再转换并检查返回值、存储模式和元素数。

```python
tag = c4d.VertexColorTag(obj.GetPolygonCount())
obj.InsertTag(tag)
if not tag.SetPerPointMode(False):
    raise RuntimeError("Cannot switch to polygon-corner colors")
if tag.IsPerPointColor() or tag.GetDataCount() != obj.GetPolygonCount():
    raise RuntimeError("Unexpected vertex color storage layout")
handle = tag.GetDataAddressW()
```

通过检查后才获取数据句柄并按多边形索引写入角点。`SetPerPointMode()` 会使此前取得的数据句柄失效。复现脚本为 `../verify_scripts/verify_tag_storage.py`。[Maxon VertexColorTag 文档](https://developers.maxon.net/docs/py/2024_3_0/modules/c4d/C4DAtom/GeListNode/BaseList2D/BaseTag/VariableTag/VertexColorTag/index.html)

## obj.KillTag(type)

- **用途**：删除对象上指定类型的 Tag
- **写法**：`obj.KillTag(c4d.Ttexture)`
