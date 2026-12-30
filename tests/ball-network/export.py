"""python export.py ball.pt ballnet.onnx   -> file for OpenCV on the Pi, checked against PyTorch"""
import sys, torch, numpy as np, cv2, onnx
from net import BallNet
n = BallNet(); n.load_state_dict(torch.load(sys.argv[1])); n.eval()
x = torch.rand(1, 3, 240, 320)
torch.onnx.export(n, (x,), sys.argv[2], input_names=["picture"], output_names=["cells"], opset_version=18, dynamo=True, external_data=False)
m = onnx.load(sys.argv[2]); onnx.checker.check_model(m); print(sorted({q.op_type for q in m.graph.node}), len(m.SerializeToString()) // 1024, "KB", cv2.__version__)
o = cv2.dnn.readNet(sys.argv[2]); o.setInput(x.numpy()); y = o.forward(); print("biggest difference", np.abs(y - n(x).detach().numpy()).max())
