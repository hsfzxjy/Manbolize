"""Per-output group-32 signed INT4 weight storage. Run on the same holdout as INT8."""

import numpy as np
import onnx
from onnx import TensorProto as T, helper, numpy_helper
from tools.conversion.quantize_bert import BASE, OUT, assess


def quantize():
    model = onnx.load(BASE)
    # ONNX added the signed 4-bit tensor type in opset 21.
    for op in model.opset_import:
        if not op.domain and op.version < 21:
            model = onnx.version_converter.convert_version(model, 21)
            break
    model.ir_version = max(model.ir_version, 10)
    nodes = []
    for t in list(model.graph.initializer):
        if t.data_type != T.FLOAT16 or len(t.dims) != 2 or np.prod(t.dims) < 200000:
            continue
        a = numpy_helper.to_array(t)
        transpose = "embeddings" not in t.name
        rows = a.T if transpose else a
        if rows.shape[1] % 32:
            continue
        groups = rows.reshape(rows.shape[0], -1, 32).astype("float32")
        scales = np.maximum(np.max(abs(groups), axis=2, keepdims=True) / 7, 1e-7)
        q = np.rint(groups / scales).clip(-7, 7).astype("int8").ravel().view("uint8") & 15
        packed = (q[::2] | (q[1::2] << 4)).tobytes()
        name = t.name
        model.graph.initializer.remove(t)
        model.graph.initializer.extend(
            [
                helper.make_tensor(name + ".int4", T.INT4, groups.shape, packed, raw=True),
                numpy_helper.from_array(scales.astype("float16"), name + ".scales"),
                numpy_helper.from_array(np.array(rows.shape, dtype=np.int64), name + ".shape"),
            ]
        )
        output = name + ".rows" if transpose else name
        nodes.extend(
            [
                helper.make_node("Cast", [name + ".int4"], [name + ".float"], to=T.FLOAT16),
                helper.make_node("Mul", [name + ".float", name + ".scales"], [name + ".groups"]),
                helper.make_node("Reshape", [name + ".groups", name + ".shape"], [output]),
            ]
        )
        if transpose:
            nodes.append(helper.make_node("Transpose", [output], [name], perm=[1, 0]))
    original = list(model.graph.node)
    del model.graph.node[:]
    model.graph.node.extend(nodes + original)
    path = OUT.with_name("roberta-int4-g32.onnx")
    onnx.save(model, path)
    assess(path)


if __name__ == "__main__":
    quantize()
