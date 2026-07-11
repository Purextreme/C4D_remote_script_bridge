import c4d


doc = c4d.documents.GetActiveDocument()
doc.StartUndo()
try:
    cube = c4d.BaseObject(c4d.Ocube)
    cube.SetName("Remote_Test_Cube")
    doc.InsertObject(cube)
    doc.AddUndo(c4d.UNDOTYPE_NEWOBJ, cube)
finally:
    doc.EndUndo()
c4d.EventAdd()
