Small neural networks. The first two are for see.py (what the robot's face reacts to). They run on the Raspberry Pi, nothing is sent anywhere.

yunet.onnx     finds faces (place and size only, it does not know who it is)
               face_detection_yunet_2023mar.onnx from OpenCV Zoo, MIT licence, Copyright (c) 2020 Shiqi Yu
nanodet.onnx   finds 80 everyday things (cup, phone, cat, ...)
               object_detection_nanodet_2022nov.onnx from OpenCV Zoo, Apache License 2.0

https://github.com/opencv/opencv_zoo   (licence texts: LICENSE_yunet.txt, LICENSE_nanodet.txt)

ballnet.onnx   HTFMORT's own network for vision.py: finds the silver and black balls (place, size, colour)
               trained Dec 29, 2026 on computer-made pictures and on the picture set "Evacuation Zone" v5
               by the team Overengineering, CC BY 4.0
               https://universe.roboflow.com/overengineering-rswji/evacuation-zone
               how it was made: tests/ball-network in the project pack, notes/ball-network.md
