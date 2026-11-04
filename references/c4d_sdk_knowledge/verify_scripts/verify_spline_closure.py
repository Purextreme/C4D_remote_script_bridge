import c4d


def main():
    doc = c4d.documents.GetActiveDocument()
    results = {}
    objects = []

    doc.StartUndo()
    try:
        existing = doc.GetFirstObject()
        while existing is not None:
            next_object = existing.GetNext()
            if existing.GetName() in (
                "Remote_Verify_Spline_SetSegment",
                "Remote_Verify_Spline_ClosedParameter",
            ):
                doc.AddUndo(c4d.UNDOTYPE_DELETEOBJ, existing)
                existing.Remove()
            existing = next_object

        points = [
            c4d.Vector(-100, -100, 0),
            c4d.Vector(100, -100, 0),
            c4d.Vector(100, 100, 0),
            c4d.Vector(-100, 100, 0),
        ]

        for name, use_parameter in (
            ("Remote_Verify_Spline_SetSegment", False),
            ("Remote_Verify_Spline_ClosedParameter", True),
        ):
            spline = c4d.SplineObject(len(points), c4d.SPLINETYPE_BEZIER)
            spline.SetName(name)
            spline.ResizeObject(len(points), 1)
            spline.SetAllPoints(points)
            spline.SetSegment(0, len(points), True)
            if use_parameter:
                spline[c4d.SPLINEOBJECT_CLOSED] = True
            spline.Message(c4d.MSG_UPDATE)
            doc.InsertObject(spline)
            doc.AddUndo(c4d.UNDOTYPE_NEWOBJ, spline)
            objects.append(spline)

            segment = spline.GetSegment(0)
            results[name] = {
                "segment": {
                    "cnt": segment["cnt"],
                    "closed": segment["closed"],
                },
                "closed_parameter": spline[c4d.SPLINEOBJECT_CLOSED],
                "is_closed": spline.IsClosed(),
            }

        for spline in objects:
            doc.AddUndo(c4d.UNDOTYPE_DELETEOBJ, spline)
            spline.Remove()
    finally:
        doc.EndUndo()

    c4d.EventAdd()
    return results


_result = main()
