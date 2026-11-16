# 文件导入导出

> 来源：`c4d.documents` / `c4d.storage`
> 文档：https://developers.maxon.net/docs/py/2024_4_0a/modules/c4d.documents/

## c4d.documents.SaveDocument(doc, name, saveflags, format)

- **用途**：保存文档到文件
- **写法**：
```python
c4d.documents.SaveDocument(doc, "C:/temp/test.c4d",
    c4d.SAVEDOCUMENTFLAGS_DIALOGSALLOWED, c4d.FORMAT_C4DEXPORT)
```
- **来源**：https://developers.maxon.net/docs/py/2024_4_0a/modules/c4d.documents/index.html#c4d.documents.SaveDocument

## c4d.documents.MergeDocument(doc, name, loadflags, thread)

- **用途**：合并文件到当前文档
- **写法**：
```python
c4d.documents.MergeDocument(doc, "C:/temp/other.c4d",
    c4d.SCENEFILTER_OBJECTS | c4d.SCENEFILTER_MATERIALS, None)
```
- **来源**：https://developers.maxon.net/docs/py/2024_4_0a/modules/c4d.documents/index.html#c4d.documents.MergeDocument

## c4d.documents.LoadDocument(name, loadflags, thread)

- **用途**：加载文档（不显示在编辑器中）
- **写法**：
```python
new_doc = c4d.documents.LoadDocument("C:/temp/test.c4d",
    c4d.SCENEFILTER_NONE, None)
```
- **来源**：https://developers.maxon.net/docs/py/2024_4_0a/modules/c4d.documents/index.html#c4d.documents.LoadDocument

## c4d.documents.LoadFile(name)

- **用途**：加载文件并在 C4D 中打开
- **写法**：`c4d.documents.LoadFile("C:/temp/test.c4d")`
- **来源**：https://developers.maxon.net/docs/py/2024_4_0a/modules/c4d.documents/index.html#c4d.documents.LoadFile

## c4d.storage.LoadDialog() / c4d.storage.SaveDialog()

- **用途**：打开文件选择对话框
- **写法**：
```python
path = c4d.storage.LoadDialog(c4d.FILESELECTTYPE_SCENES, "选择文件")
path = c4d.storage.SaveDialog(c4d.FILESELECTTYPE_SCENES, "保存文件")
```
- **来源**：https://developers.maxon.net/docs/py/2024_4_0a/modules/c4d.storage/index.html#c4d.storage.LoadDialog

## RenderDocument 的内存预览与输出隔离

C4D 2024.5.1 实测，场景的保存设置指向无效路径时，内存预览也可能触发 Unable to write file...，阻塞主线程。预览只需要内存位图时，先用 RenderData 的副本关闭全局、普通图片和多通道保存，再显式写出所需 PNG。

~~~python
settings = doc.GetActiveRenderData().GetDataInstance().GetClone(c4d.COPYFLAGS_NONE)
settings[c4d.RDATA_GLOBALSAVE] = False
settings[c4d.RDATA_SAVEIMAGE] = False
settings[c4d.RDATA_MULTIPASS_SAVEIMAGE] = False
~~~
