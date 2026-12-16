import sys, types
for m in ["cv2","mediapipe","mediapipe.tasks","mediapipe.tasks.python","mediapipe.tasks.python.vision"]:
    sys.modules[m]=types.ModuleType(m)
sys.modules["mediapipe.tasks.python"].BaseOptions=object
v=sys.modules["mediapipe.tasks.python.vision"]
for n in ["GestureRecognizer","GestureRecognizerOptions","PoseLandmarker","PoseLandmarkerOptions","RunningMode"]: setattr(v,n,object)
