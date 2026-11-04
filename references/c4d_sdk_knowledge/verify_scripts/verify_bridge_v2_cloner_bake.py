import json

import c4d


CLONER_TYPE_ID = 1018544
FRAME_COUNT = 3
INSTANCE_LIMIT = 2


def iter_tracks(node):
    track = node.GetFirstCTrack()
    while track:
        yield track
        track = track.GetNext()


def add_component_track(node, parameter_id, component_id):
    desc_id = c4d.DescID(
        c4d.DescLevel(parameter_id, c4d.DTYPE_VECTOR, 0),
        c4d.DescLevel(component_id, c4d.DTYPE_REAL, 0),
    )
    track = c4d.CTrack(node, desc_id)
    node.InsertTrackSorted(track)
    return track


def vector_components(value):
    return (value.x, value.y, value.z)


def matrix_error(left, right):
    return max(
        (left.off - right.off).GetLength(),
        (left.v1 - right.v1).GetLength(),
        (left.v2 - right.v2).GetLength(),
        (left.v3 - right.v3).GetLength(),
    )


def main():
    original_doc = c4d.documents.GetActiveDocument()
    temp_doc = c4d.documents.BaseDocument()
    inserted = False

    try:
        c4d.documents.InsertBaseDocument(temp_doc)
        inserted = True
        c4d.documents.SetActiveDocument(temp_doc)

        cloner = c4d.BaseObject(CLONER_TYPE_ID)
        if cloner is None:
            raise RuntimeError("could not create a MoGraph Cloner")
        cloner.SetName("BridgeV2_Verify_Cloner")
        temp_doc.InsertObject(cloner)

        source = c4d.BaseObject(c4d.Ocube)
        source.SetName("BridgeV2_Verify_Source")
        source.InsertUnder(cloner)

        result_root = c4d.BaseObject(c4d.Onull)
        result_root.SetName("BridgeV2_Verify_Result")
        temp_doc.InsertObject(result_root)

        fps = temp_doc.GetFps()
        original_time = temp_doc.GetTime()
        baked_objects = []
        baked_tracks = []
        expected_by_frame = {}

        try:
            temp_doc.SetTime(c4d.BaseTime(0, fps))
            temp_doc.ExecutePasses(None, True, True, True, c4d.BUILDFLAGS_0)
            mo_data = c4d.modules.mograph.GeGetMoData(cloner)
            if mo_data is None:
                raise RuntimeError("Cloner did not produce MoData")
            matrices = mo_data.GetArray(c4d.MODATA_MATRIX)
            instance_count = min(len(matrices), INSTANCE_LIMIT)
            if instance_count < 1:
                raise RuntimeError("Cloner produced no instances")

            for index in range(instance_count):
                baked = source.GetClone()
                baked.SetName("BridgeV2_Verify_Baked_{:02d}".format(index))
                baked.InsertUnderLast(result_root)
                tracks = []
                for parameter_id in (
                    c4d.ID_BASEOBJECT_REL_POSITION,
                    c4d.ID_BASEOBJECT_REL_SCALE,
                    c4d.ID_BASEOBJECT_REL_ROTATION,
                ):
                    for component_id in (c4d.VECTOR_X, c4d.VECTOR_Y, c4d.VECTOR_Z):
                        tracks.append(add_component_track(baked, parameter_id, component_id))
                baked_objects.append(baked)
                baked_tracks.append(tracks)

            for frame in range(FRAME_COUNT):
                time = c4d.BaseTime(frame, fps)
                temp_doc.SetTime(time)
                temp_doc.ExecutePasses(None, True, True, True, c4d.BUILDFLAGS_0)
                mo_data = c4d.modules.mograph.GeGetMoData(cloner)
                matrices = mo_data.GetArray(c4d.MODATA_MATRIX)
                expected_by_frame[frame] = []

                for index, (baked, tracks) in enumerate(zip(baked_objects, baked_tracks)):
                    expected = cloner.GetMg() * matrices[index]
                    expected_by_frame[frame].append(expected)
                    baked.SetMg(expected)
                    values = (
                        vector_components(baked.GetRelPos()),
                        vector_components(baked.GetRelScale()),
                        vector_components(baked.GetRelRot()),
                    )
                    for track, value in zip(tracks, sum(values, ())):
                        curve = track.GetCurve()
                        key = curve.AddKey(time)["key"]
                        key.SetValue(curve, value)
                        key.SetInterpolation(curve, c4d.CINTERPOLATION_LINEAR)

            max_error = 0.0
            for frame in range(FRAME_COUNT):
                temp_doc.SetTime(c4d.BaseTime(frame, fps))
                temp_doc.ExecutePasses(None, True, True, True, c4d.BUILDFLAGS_0)
                for index, baked in enumerate(baked_objects):
                    max_error = max(
                        max_error,
                        matrix_error(baked.GetMg(), expected_by_frame[frame][index]),
                    )

            track_counts = [sum(1 for _ in iter_tracks(obj)) for obj in baked_objects]
            key_counts = [
                [track.GetCurve().GetKeyCount() for track in iter_tracks(obj)]
                for obj in baked_objects
            ]
            assert track_counts == [9] * instance_count, track_counts
            assert all(count == FRAME_COUNT for counts in key_counts for count in counts), key_counts
            assert max_error < 1e-9, max_error

            return {
                "frame_count": FRAME_COUNT,
                "instance_count": instance_count,
                "key_counts": key_counts,
                "max_matrix_error": max_error,
                "track_counts": track_counts,
            }
        finally:
            temp_doc.SetTime(original_time)
    finally:
        if original_doc is not None:
            c4d.documents.SetActiveDocument(original_doc)
        if inserted:
            c4d.documents.KillDocument(temp_doc)
        c4d.EventAdd()


_result = main()
print(json.dumps(_result, sort_keys=True))
