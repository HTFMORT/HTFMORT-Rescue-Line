# BallNet: HTFMORT's own ball network

Finds the silver and black balls. Made like YOLO (one look at the whole picture, a grid of cells, every
cell answers), but tiny and only for two things. Runs in `pi/vision.py` with OpenCV, model file
`pi/models/ballnet.onnx`.

| File | What it does |
|---|---|
| `net.py` | the network itself, 40 lines |
| `makeballs.py` | computer-made pictures: a small ray tracer, a silver ball really mirrors floor, walls and robot |
| `assets.py` | cuts carpet, room and the robot's arm out of our own recording |
| `gen.py` | writes the computer-made pictures: `python gen.py <folder> <first number> <count> [matt]` |
| `prep.py` | reads the real pictures (YOLO labels), takes out those that look like a test picture |
| `train.py` | the training: `python train.py 24 ball.pt`, then with the matt and near balls added `python train.py 8 ball2.pt ball.pt` |
| `export.py` | turns `ball.pt` into `ballnet.onnx` and checks that both give the same numbers |
| `measure.py` | counts found, missed and false balls: `python measure.py <pi folder> ai` or `classic` |
| `simcollect.py` | the whole server with the simulated robot collects 3 balls |

Needs: Python, `pip install torch numpy opencv-python-headless onnx onnxscript`. The paths `/tmp/w/...` inside
the files are from the machine it was trained on: change them first.

## Whose work is in it (rule 1.4.4 and 1.4.6)
- Real training pictures: "Evacuation Zone" v5 by the team Overengineering, licence CC BY 4.0,
  https://universe.roboflow.com/overengineering-rswji/evacuation-zone . Say their name in the documentation.
- The idea of the grid: YOLO (Redmon and others, 2016) and CenterNet (Zhou and others, 2019). No code or
  trained numbers of them are used.
- The code was written with Claude (Anthropic): the 2027 rules ask to say so and how it was used.

## How to explain it to the judges
1. The picture is made smaller, 320 x 240, and goes through 15 layers of little filters. The first ones see edges,
   the later ones see bigger things: a round outline, a shadow under it, a mirror picture of the room.
2. At the end there is a grid of 40 x 30 cells. Every cell gives 5 numbers: silver ball here? black ball here?
   how far is the centre to the right and down? how big is the ball?
3. The filters are 353,521 numbers. At the start they are random. In the training the network guesses, the program
   measures how wrong it was and moves every number a tiny bit in the better direction, about 300,000 pictures long.
4. A silver ball has no colour of its own, it shows its surroundings. That's why we calculated mirror balls with a ray tracer.
5. Afterwards the depth camera and the floor check it: is it on the floor, is it as big as a ball?
