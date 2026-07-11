# 把多个对象放到 Null 下

## 适用场景

将选中的多个对象分组到一个 Null 对象下

## 依赖 API

- `doc.GetActiveObjects(c4d.GETACTIVEOBJECTFLAGS_0)` — verified in C4D 2024.5.1
- `c4d.BaseObject(c4d.Onull)` — verified in C4D 2024.5.1
- `obj.InsertUnder(parent)`
- `doc.AddUndo(c4d.UNDOTYPE_HIERARCHY_PSR, obj)`

## 最小脚本

```python
import c4d

def main():
    doc = c4d.documents.GetActiveDocument()
    sel = doc.GetActiveObjects(c4d.GETACTIVEOBJECTFLAGS_0)
    if not sel:
        return

    doc.StartUndo()

    null = c4d.BaseObject(c4d.Onull)
    null.SetName("Group")
    doc.InsertObject(null)
    doc.AddUndo(c4d.UNDOTYPE_NEWOBJ, null)

    for obj in sel:
        global_matrix = obj.GetMg()
        doc.AddUndo(c4d.UNDOTYPE_HIERARCHY_PSR, obj)
        obj.InsertUnder(null)
        obj.SetMg(global_matrix)

    doc.EndUndo()
    c4d.EventAdd()

main()
```

## 注意事项

- `GETACTIVEOBJECTFLAGS_0 == 0`，verified in C4D 2024.5.1
- 多选返回数量正常，但返回顺序可能是后选对象优先；不要依赖顺序。
- 层级变更使用 `UNDOTYPE_HIERARCHY_PSR`
- `InsertUnder()` 保留 local matrix 而不是 global matrix。分组后要保持对象世界位置时，先保存 `GetMg()`，插入后再 `SetMg()`；verified in C4D 2024.5.1。
