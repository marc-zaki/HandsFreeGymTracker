// GymMirror.cs  (Androws, Phase IV - Unity AR)
//
// Put this on the Vuforia Image Target. It builds the AR objects as children
// of the target (so Vuforia shows/hides and moves them with the printed image)
// and moves them when HubClient reports an event:
//
//   1. COACH avatar  - repeats every counted rep (squat down, curl, press) and
//                      raises its hand when the user makes a hand gesture.
//   2. DUMBBELL      - follows the user's hand (or the YOLO-tracked object)
//                      across the target and lifts on each curl/press rep.
//   3. REP BOARD     - 3D text: name, exercise, reps, last action, mood.
//   4. HAND MARKER   - a small disc where the user's hand is.
//
// All animation is done by hand in Update() with a timer and Mathf.Sin
// (no Animator), so every movement is one line you can point at:
//     progress p goes 0 -> 1 over moveDuration seconds,
//     amount   s = sin(p * PI) goes 0 -> 1 -> 0  (down and back up = one rep).
//
// Coordinates: everything lives under a child "Stage" whose scale is stageSize.
// Inside the Stage the printed image spans x = -0.5..0.5 and z = -0.5..0.5,
// y is "up" out of the paper. Change stageSize if the objects look too big/small.

using UnityEngine;

public class GymMirror : MonoBehaviour
{
    [Header("Size: width of the printed target in scene units")]
    public float stageSize = 0.2f;

    [Header("Hand / object mapping")]
    public bool flipX = true;          // camera x is unmirrored, the AR view is a mirror

    [Header("Animation")]
    public float moveDuration = 1.0f;  // seconds for one repeated rep
    public float waveDuration = 1.2f;  // seconds the coach waves after a gesture

    [Header("Optional: your own models (leave empty to use primitives)")]
    public GameObject dumbbellPrefab;  // replaces the primitive dumbbell
    public GameObject extraPrefab;     // e.g. the Lab 10 model; it jumps on each rep

    // ---- objects built in Awake ----
    private Transform stage;
    private Transform coachLegs, coachUpper, leftArm, rightArm;
    private Renderer coachHead;
    private Transform dumbbell;
    private Transform handMarker;
    private Renderer handMarkerRenderer;
    private Transform boardRoot;       // panel + text; turned to face the camera every frame
    private TextMesh board;
    private Transform extra;
    private Vector3 extraBasePos;

    // ---- state filled by events ----
    private string userName = "-";
    private string exercise = "-";
    private string lastAction = "-";
    private string mood = "-";
    private string tracking = "-";
    private int reps = 0;
    private string screen = "";
    private string faultText = "";
    private float faultUntil = -10f;

    private string currentMove = "";   // which rep the coach is repeating
    private float moveStart = -10f;    // when it started (Time.time)
    private float waveStart = -10f;    // when the last gesture arrived

    private Vector3 handPos;           // in Stage coordinates
    private float lastHandTime = -10f;
    private Vector3 objectPos;
    private float lastObjectTime = -10f;

    private const float LegLength = 0.22f;
    private static readonly Vector3 DumbbellRest = new Vector3(0.05f, 0f, -0.25f);

    // =====================================================================
    // Setup
    // =====================================================================

    // Awake runs before Vuforia's Start, so Vuforia hides our objects
    // together with the rest of the target until the image is seen.
    void Awake()
    {
        stage = new GameObject("Stage").transform;
        stage.SetParent(transform, false);
        stage.localScale = Vector3.one * stageSize;

        BuildCoach();
        BuildDumbbell();
        BuildHandMarker();
        BuildBoard();

        if (extraPrefab != null)
        {
            extra = Instantiate(extraPrefab, stage).transform;
            extraBasePos = new Vector3(0.35f, 0f, -0.2f);
            extra.localPosition = extraBasePos;
        }
    }

    // Subscribe to the hub's events while this object is enabled.
    void OnEnable()
    {
        HubClient.OnEvent += HandleEvent;
        HubClient.OnScreen += HandleScreen;
    }
    void OnDisable()
    {
        HubClient.OnEvent -= HandleEvent;
        HubClient.OnScreen -= HandleScreen;
    }

    // The phone changed screen. A new live set (screen "04") starts counting from 0,
    // like the phone does, and the picked exercise goes on the board.
    void HandleScreen(string id, string pickedExercise)
    {
        if (id == "04" && screen != "04") reps = 0;
        screen = id;
        if (!string.IsNullOrEmpty(pickedExercise)) exercise = pickedExercise;
    }

    // =====================================================================
    // Events from the hub (called by HubClient on the main thread)
    // =====================================================================
    void HandleEvent(GymEvent e)
    {
        switch (e.type)
        {
            case "rep":                       // a counted rep {move, score}
                reps++;
                // move can be null when DollarPy did not classify it: use the picked exercise.
                string repMove = string.IsNullOrEmpty(e.move) ? exercise : e.move;
                lastAction = "rep: " + repMove + "  (score " + e.score.ToString("0.00") + ")";
                PlayMove(repMove);
                break;

            case "action":                    // $1 result {source, move, score}
                lastAction = e.move + "  ($1 " + e.source + ", " + e.score.ToString("0.00") + ")";
                PlayMove(e.move);             // no reps++ : the "rep" event counts reps
                break;

            case "gesture":                   // thumbsUp / thumbsDown / palm / point {g, src}
                lastAction = "gesture: " + e.g + (e.src == "object" ? " (object)" : "");
                waveStart = Time.time;        // the coach raises its hand like the user
                break;

            case "hand":                      // cursor position {x, y, shape}
                handPos = CameraToStage(e.x, e.y);
                lastHandTime = Time.time;
                // shape "object" = the YOLO object is being used as the cursor.
                tracking = e.shape == "object" ? "object cursor"
                         : "hand (" + (string.IsNullOrEmpty(e.shape) ? "?" : e.shape) + ")";
                SetMarkerColor(e.shape);
                break;

            case "object":                    // YOLO box {label, x, y, w, h, id}
                objectPos = CameraToStage(e.x, e.y);
                lastObjectTime = Time.time;
                tracking = "object: " + e.label + " #" + e.id;
                break;

            case "emotion":                   // {label, score}
                mood = e.label;
                SetHeadColor(e.label);
                break;

            case "face:id":                   // {name, confidence}
                if (!string.IsNullOrEmpty(e.name) && e.name != "unknown") userName = e.name;
                break;

            case "profile:loaded":            // {name, ...}  (other fields ignored)
                if (!string.IsNullOrEmpty(e.name)) userName = e.name;
                break;

            case "move":                      // {exercise}: reps of a DIFFERENT exercise than picked
                lastAction = "wrong move: doing " + e.exercise + ", picked " + exercise;
                break;

            case "fault":                     // form fault {kind}
                faultText = e.kind;
                faultUntil = Time.time + 1.5f;          // on screen at least 1.5 s
                break;

            // Any other event type (distance, voice, gaze, ...) is ignored.
        }
    }

    // Start the coach's (and dumbbell's) animation for one rep.
    void PlayMove(string move)
    {
        currentMove = move;
        moveStart = Time.time;
    }

    // Camera coordinates (0..1, origin top-left, NOT mirrored) -> Stage position.
    Vector3 CameraToStage(float cx, float cy)
    {
        cx = Mathf.Clamp01(cx);
        cy = Mathf.Clamp01(cy);
        if (flipX) cx = 1f - cx;           // mirror, so your right hand moves right

        float sx = (cx - 0.5f) * 0.9f;     // -0.45 .. 0.45 across the image
        float sz = (0.5f - cy) * 0.9f;     // top of the camera = far edge of the image
        return new Vector3(sx, 0f, sz);
    }

    // =====================================================================
    // Animation, every frame
    // =====================================================================
    void Update()
    {
        float now = Time.time;

        // --- 1. How far into the current rep are we? s: 0 -> 1 -> 0 ---
        float p = (now - moveStart) / moveDuration;
        float s = (p >= 0f && p <= 1f) ? Mathf.Sin(p * Mathf.PI) : 0f;

        float squat = 0f, curl = 0f, press = 0f;
        if (currentMove == "squat" || currentMove == "push-up" || currentMove == "pushup") squat = s;
        else if (currentMove == "curl") curl = s;
        else if (currentMove == "press") press = s;

        // Gesture wave: true for waveDuration seconds after a gesture event.
        float wp = (now - waveStart) / waveDuration;
        bool waving = wp >= 0f && wp <= 1f;

        // Small "breathing" so the coach never looks frozen.
        float breathe = 0.004f * Mathf.Sin(now * 2f);

        // --- 2. Coach pose ---
        // Squat: legs get shorter (scale y) and the upper body drops by the same amount.
        coachLegs.localScale = new Vector3(1f, 1f - 0.4f * squat, 1f);
        coachUpper.localPosition = new Vector3(0f, -0.4f * squat * LegLength + breathe, 0f);

        // Arms hang down. Rotating around x swings the hand forward (curl, squat),
        // rotating around z lifts it out to the side and up (press).
        float forward = 130f * curl + 90f * squat;
        leftArm.localRotation = Quaternion.Euler(forward, 0f, -170f * press);
        if (waving)
            rightArm.localRotation = Quaternion.Euler(0f, 0f, 150f + 25f * Mathf.Sin(now * 15f));
        else
            rightArm.localRotation = Quaternion.Euler(forward, 0f, 170f * press);

        // --- 3. Dumbbell: follow the object, else the hand, else rest by the coach ---
        Vector3 target = DumbbellRest;
        if (now - lastObjectTime < 0.5f) target = objectPos;
        else if (now - lastHandTime < 1.0f) target = handPos;

        float lift = 0.25f * curl + 0.35f * press;     // goes up on curl/press reps
        target.y = 0.04f + lift;
        // Each frame, cover part of the remaining distance (10 x deltaTime):
        // the dumbbell glides after the hand instead of jumping 12 times a second.
        dumbbell.localPosition = Vector3.Lerp(dumbbell.localPosition, target, Mathf.Clamp01(10f * Time.deltaTime));
        dumbbell.localRotation = Quaternion.Euler(-60f * curl, 0f, 0f);

        // --- 4. Hand marker: only while hand events keep coming ---
        bool handVisible = now - lastHandTime < 1.0f;
        handMarker.gameObject.SetActive(handVisible);
        if (handVisible)
        {
            handMarker.localPosition = handPos + new Vector3(0f, 0.005f, 0f);
            float pulse = waving ? 1f + 0.5f * Mathf.Sin(now * 15f) : 1f;  // pulses on a gesture
            handMarker.localScale = new Vector3(0.08f * pulse, 0.003f, 0.08f * pulse);
        }

        // --- 5. Your own model (if any) jumps with each rep ---
        if (extra != null) extra.localPosition = extraBasePos + new Vector3(0f, 0.08f * s, 0f);

        // --- 6. Rep board text ---
        board.text = BoardText(now);
    }

    // LateUpdate runs after every Update, so the camera (moved by Vuforia this
    // frame) is already in place. Turn the board to face it ("billboard"), with
    // the camera's up as up: the text then reads correctly however the printout
    // is held (tilted, sideways or upside down).
    void LateUpdate()
    {
        Camera cam = Camera.main;   // the AR Camera is tagged MainCamera
        if (cam == null) return;
        // 3D text is readable from behind its forward axis, so forward must point
        // from the camera to the board.
        Vector3 away = boardRoot.position - cam.transform.position;
        if (away.sqrMagnitude > 1e-6f)
            boardRoot.rotation = Quaternion.LookRotation(away, cam.transform.up);
    }

    string BoardText(float now)
    {
        if (!HubClient.Connected)
            return "Waiting for the engine...\n(start hub.py on the Mac)";

        string text =
            "User: " + userName + "\n" +
            "Exercise: " + exercise + "\n" +
            "Reps: " + reps + "\n" +
            "Last: " + lastAction + "\n" +
            "Mood: " + mood + "   Tracking: " + tracking;

        // Faults are shown as text (not colour only) for at least 1.5 s.
        if (now < faultUntil)
            text += "\n<color=#ff5050>FIX: " + faultText + "</color>";
        return text;
    }

    // =====================================================================
    // Colours
    // =====================================================================
    void SetHeadColor(string emotion)
    {
        Color c = new Color(1f, 0.85f, 0.7f);                 // neutral skin
        if (emotion == "happy") c = new Color(1f, 0.9f, 0.2f);
        else if (emotion == "sad") c = new Color(0.4f, 0.6f, 1f);
        else if (emotion == "angry") c = new Color(1f, 0.3f, 0.3f);
        else if (emotion == "surprise") c = new Color(1f, 0.6f, 0.2f);
        else if (emotion == "fear") c = new Color(0.7f, 0.5f, 1f);
        else if (emotion == "disgust") c = new Color(0.5f, 0.8f, 0.3f);
        coachHead.material.color = c;
    }

    void SetMarkerColor(string shape)
    {
        Color c = Color.cyan;                                       // any other hand shape
        if (shape == "object") c = new Color(1f, 0.6f, 0.2f);       // orange: the object is the cursor
        else if (shape == "Open_Palm") c = Color.white;
        else if (shape == "Closed_Fist") c = new Color(0.3f, 0.5f, 1f);
        handMarkerRenderer.material.color = c;
    }

    // =====================================================================
    // Building the objects from Unity primitives
    // =====================================================================
    void BuildCoach()
    {
        // The coach stands on the left of the image, facing the viewer (-z).
        Transform coach = MakeEmpty("Coach", stage, new Vector3(-0.25f, 0f, 0.05f));
        Color shirt = new Color(0.1f, 0.7f, 0.4f);
        Color skin = new Color(1f, 0.85f, 0.7f);
        Color pants = new Color(0.2f, 0.2f, 0.3f);

        // Legs: the cubes are children of "Legs" at y = half their length, so
        // scaling Legs in y shortens them while the feet stay on the paper.
        coachLegs = MakeEmpty("Legs", coach, Vector3.zero);
        MakePart(PrimitiveType.Cube, "LegL", coachLegs, new Vector3(-0.035f, LegLength / 2, 0f), new Vector3(0.05f, LegLength, 0.05f), pants);
        MakePart(PrimitiveType.Cube, "LegR", coachLegs, new Vector3(0.035f, LegLength / 2, 0f), new Vector3(0.05f, LegLength, 0.05f), pants);

        // Upper body: moves down when squatting.
        coachUpper = MakeEmpty("Upper", coach, Vector3.zero);
        MakePart(PrimitiveType.Cube, "Torso", coachUpper, new Vector3(0f, 0.32f, 0f), new Vector3(0.13f, 0.2f, 0.07f), shirt);
        coachHead = MakePart(PrimitiveType.Sphere, "Head", coachUpper, new Vector3(0f, 0.48f, 0f), Vector3.one * 0.1f, skin).GetComponent<Renderer>();

        // Arms: an empty "shoulder" pivot, with the arm hanging below it,
        // so rotating the pivot swings the whole arm around the shoulder.
        // Left/right are as the USER sees them (the coach is a mirror).
        leftArm = MakeEmpty("ShoulderL", coachUpper, new Vector3(-0.09f, 0.41f, 0f));
        MakePart(PrimitiveType.Cube, "ArmL", leftArm, new Vector3(0f, -0.095f, 0f), new Vector3(0.04f, 0.19f, 0.04f), shirt);
        MakePart(PrimitiveType.Sphere, "HandL", leftArm, new Vector3(0f, -0.2f, 0f), Vector3.one * 0.05f, skin);

        rightArm = MakeEmpty("ShoulderR", coachUpper, new Vector3(0.09f, 0.41f, 0f));
        MakePart(PrimitiveType.Cube, "ArmR", rightArm, new Vector3(0f, -0.095f, 0f), new Vector3(0.04f, 0.19f, 0.04f), shirt);
        MakePart(PrimitiveType.Sphere, "HandR", rightArm, new Vector3(0f, -0.2f, 0f), Vector3.one * 0.05f, skin);
    }

    void BuildDumbbell()
    {
        if (dumbbellPrefab != null)
        {
            dumbbell = Instantiate(dumbbellPrefab, stage).transform;
        }
        else
        {
            dumbbell = MakeEmpty("Dumbbell", stage, Vector3.zero);
            Color metal = new Color(0.6f, 0.6f, 0.65f);
            Color plate = new Color(0.15f, 0.15f, 0.15f);
            // Unity's cylinder is 2 units tall along y; rotate it 90 deg to lie along x.
            Quaternion alongX = Quaternion.Euler(0f, 0f, 90f);
            MakePart(PrimitiveType.Cylinder, "Bar", dumbbell, Vector3.zero, new Vector3(0.015f, 0.07f, 0.015f), metal).transform.localRotation = alongX;
            MakePart(PrimitiveType.Cylinder, "PlateL", dumbbell, new Vector3(-0.06f, 0f, 0f), new Vector3(0.06f, 0.012f, 0.06f), plate).transform.localRotation = alongX;
            MakePart(PrimitiveType.Cylinder, "PlateR", dumbbell, new Vector3(0.06f, 0f, 0f), new Vector3(0.06f, 0.012f, 0.06f), plate).transform.localRotation = alongX;
        }
        dumbbell.localPosition = DumbbellRest + new Vector3(0f, 0.04f, 0f);
    }

    void BuildHandMarker()
    {
        GameObject disc = MakePart(PrimitiveType.Cylinder, "HandMarker", stage, Vector3.zero, new Vector3(0.08f, 0.003f, 0.08f), Color.cyan);
        handMarker = disc.transform;
        handMarkerRenderer = disc.GetComponent<Renderer>();
        disc.SetActive(false);   // hidden until the first "hand" event
    }

    void BuildBoard()
    {
        // "Board" floats above the far edge of the image. Its panel and text are
        // children, so turning boardRoot (see LateUpdate) turns both together.
        boardRoot = MakeEmpty("Board", stage, new Vector3(0f, 0.75f, 0.45f));

        // A dark panel, 1.2 wide so the longest line fits.
        MakePart(PrimitiveType.Cube, "BoardPanel", boardRoot, Vector3.zero, new Vector3(1.2f, 0.42f, 0.02f), new Color(0.08f, 0.08f, 0.1f));

        GameObject textObj = new GameObject("BoardText");
        textObj.transform.SetParent(boardRoot, false);
        textObj.transform.localPosition = new Vector3(-0.57f, 0.19f, -0.015f);   // top-left, just in front of the panel
        board = textObj.AddComponent<TextMesh>();
        board.anchor = TextAnchor.UpperLeft;
        board.fontSize = 64;            // big font + small characterSize = sharp text
        board.characterSize = 0.0085f;
        board.color = Color.white;
        board.richText = true;          // allows <color> for the fault line

        Font font = LoadBuiltinFont();
        if (font != null)
        {
            board.font = font;
            textObj.GetComponent<MeshRenderer>().material = font.material;
        }
        board.text = "Waiting for the engine...";
    }

    // Unity's built-in font is called "Arial.ttf" up to 2022.1 (the lab's 2021.3)
    // and "LegacyRuntime.ttf" from 2022.2. Asking for the wrong one logs an error,
    // so the compiler picks the right name for the Unity version in use.
    Font LoadBuiltinFont()
    {
#if UNITY_2022_2_OR_NEWER
        return Resources.GetBuiltinResource<Font>("LegacyRuntime.ttf");
#else
        return Resources.GetBuiltinResource<Font>("Arial.ttf");
#endif
    }

    // Small helpers so the build code above stays short.
    Transform MakeEmpty(string name, Transform parent, Vector3 localPos)
    {
        Transform t = new GameObject(name).transform;
        t.SetParent(parent, false);
        t.localPosition = localPos;
        return t;
    }

    GameObject MakePart(PrimitiveType type, string name, Transform parent, Vector3 localPos, Vector3 localScale, Color color)
    {
        GameObject go = GameObject.CreatePrimitive(type);
        go.name = name;
        Destroy(go.GetComponent<Collider>());       // we never click them; no physics needed
        go.transform.SetParent(parent, false);
        go.transform.localPosition = localPos;
        go.transform.localScale = localScale;
        go.GetComponent<Renderer>().material.color = color;
        return go;
    }
}
