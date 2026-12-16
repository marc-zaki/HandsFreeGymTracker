// GymMirror: the AR scene. Put it on the Vuforia ImageTarget; it shows several gym objects on the
// target and makes them copy the user, live, from the engine's events (via HubClient):
//
//   1. Coach avatar   repeats every counted rep: squats down for a squat, raises its arm for a
//                     curl or press, dips for a push-up; jumps on a thumbs up, shakes on thumbs down.
//   2. Dumbbell       follows the user's hand (or the tracked object) across the target, and curls
//                     up with each rep.
//   3. Rep board      the user's name, exercise, rep count, last action and mood.
//   4. Hand marker    a small sphere where the hand cursor is (cyan) or the object is (orange).
//
// Assign your own models (e.g. the coach model from Lab 10) to coach / dumbbell / coachArm; anything
// left empty is built from primitives, so the scene works with nothing but an image target.
using UnityEngine;

public class GymMirror : MonoBehaviour
{
    public Transform coach;     // optional: your avatar model
    public Transform coachArm;  // optional: the arm to raise on a curl/press (pivot at the shoulder)
    public Transform dumbbell;  // optional: your dumbbell model
    public TextMesh board;      // optional: a 3D text for the rep board
    public float areaSize = 0.25f; // half-width, in target units, that the hand moves the dumbbell over

    Transform marker;
    Vector3 coachBase, coachScale, dumbbellHome, dumbbellTarget;
    float repAnim = -1f, jumpAnim = -1f, shakeAnim = -1f;
    string lastMove = "", user = "", mood = "", exercise = "";
    int reps;
    Color markerHand = new Color(0.2f, 0.9f, 1f), markerObject = new Color(1f, 0.6f, 0.1f);

    void Start()
    {
        if (!coach) coach = BuildCoach();
        if (!dumbbell) dumbbell = BuildDumbbell();
        if (!board) board = BuildBoard();
        marker = GameObject.CreatePrimitive(PrimitiveType.Sphere).transform;
        marker.SetParent(transform, false);
        marker.localScale = Vector3.one * 0.02f;
        marker.localPosition = new Vector3(0, 0.02f, 0);
        coachBase = coach.localPosition;
        coachScale = coach.localScale;
        dumbbellHome = dumbbell.localPosition;
        dumbbellTarget = dumbbellHome;
        HubClient.OnEvent += Handle;
        DrawBoard();
    }

    void OnDestroy() => HubClient.OnEvent -= Handle;

    void Handle(GymEvent e)
    {
        switch (e.type)
        {
            case "rep":
                reps++;
                lastMove = string.IsNullOrEmpty(e.move) ? exercise : e.move;
                repAnim = 0f;
                break;
            case "gesture":
                if (e.g == "thumbsUp") jumpAnim = 0f;
                if (e.g == "thumbsDown" || e.g == "palm") shakeAnim = 0f;
                break;
            case "hand":
            case "object":
                // Camera x is not mirrored; the AR view faces the user like a mirror, so flip x.
                var p = new Vector3((0.5f - e.x) * 2f * areaSize, 0.05f + (1f - e.y) * areaSize, 0);
                marker.localPosition = p;
                marker.GetComponent<Renderer>().material.color = e.type == "object" || e.shape == "object" ? markerObject : markerHand;
                dumbbellTarget = new Vector3(p.x, dumbbellHome.y + p.y * 0.5f, dumbbellHome.z);
                break;
            case "action":
                lastMove = $"{e.move} ({e.source})";
                break;
            case "emotion":
                mood = e.label;
                break;
            case "profile:loaded":
            case "face:id":
                if (!string.IsNullOrEmpty(e.name) && e.name != "unknown") user = e.name;
                break;
            case "move":
                lastMove = $"wrong move: {e.exercise}";
                break;
        }
        DrawBoard();
    }

    void Update()
    {
        // Rep: 0.8 s down-and-up (squat/push-up) or arm up-and-down (curl/press)
        if (repAnim >= 0f)
        {
            repAnim += Time.deltaTime / 0.8f;
            float k = Mathf.Sin(Mathf.Clamp01(repAnim) * Mathf.PI);
            bool arms = lastMove.StartsWith("curl") || lastMove.StartsWith("press");
            if (arms && coachArm) coachArm.localRotation = Quaternion.Euler(0, 0, -150f * k);
            else coach.localScale = new Vector3(coachScale.x, coachScale.y * (1f - 0.35f * k), coachScale.z);
            dumbbell.localRotation = Quaternion.Euler(0, 0, 90f * k);
            if (repAnim >= 1f) { repAnim = -1f; coach.localScale = coachScale; if (coachArm) coachArm.localRotation = Quaternion.identity; }
        }
        if (jumpAnim >= 0f)
        {
            jumpAnim += Time.deltaTime / 0.6f;
            coach.localPosition = coachBase + Vector3.up * 0.06f * Mathf.Sin(Mathf.Clamp01(jumpAnim) * Mathf.PI);
            if (jumpAnim >= 1f) jumpAnim = -1f;
        }
        if (shakeAnim >= 0f)
        {
            shakeAnim += Time.deltaTime / 0.6f;
            coach.localRotation = Quaternion.Euler(0, 25f * Mathf.Sin(shakeAnim * Mathf.PI * 6f) * (1f - shakeAnim), 0);
            if (shakeAnim >= 1f) { shakeAnim = -1f; coach.localRotation = Quaternion.identity; }
        }
        dumbbell.localPosition = Vector3.Lerp(dumbbell.localPosition, dumbbellTarget, 10f * Time.deltaTime);
        if (board) board.color = HubClient.Connected ? Color.white : new Color(1f, 0.5f, 0.5f);
    }

    void DrawBoard()
    {
        if (!board) return;
        board.text = HubClient.Connected || reps > 0
            ? $"{(user == "" ? "Gym Tracker" : user)}\nReps: {reps}\n{lastMove}\n{(mood == "" ? "" : "mood: " + mood)}"
            : "Waiting for the engine…";
    }

    // ---------- primitive stand-ins ----------
    Transform Part(PrimitiveType t, Transform parent, Vector3 pos, Vector3 scale, Color c)
    {
        var go = GameObject.CreatePrimitive(t);
        go.transform.SetParent(parent, false);
        go.transform.localPosition = pos;
        go.transform.localScale = scale;
        go.GetComponent<Renderer>().material.color = c;
        return go.transform;
    }

    Transform BuildCoach()
    {
        var root = new GameObject("Coach").transform;
        root.SetParent(transform, false);
        root.localPosition = new Vector3(-0.12f, 0, 0);
        var skin = new Color(0.95f, 0.8f, 0.65f);
        var shirt = new Color(0.2f, 0.85f, 0.5f);
        Part(PrimitiveType.Capsule, root, new Vector3(0, 0.09f, 0), new Vector3(0.06f, 0.06f, 0.04f), shirt);
        Part(PrimitiveType.Sphere, root, new Vector3(0, 0.17f, 0), Vector3.one * 0.045f, skin);
        var arm = new GameObject("ArmPivot").transform;
        arm.SetParent(root, false);
        arm.localPosition = new Vector3(0.04f, 0.13f, 0);
        Part(PrimitiveType.Capsule, arm, new Vector3(0, -0.04f, 0), new Vector3(0.018f, 0.04f, 0.018f), skin);
        if (!coachArm) coachArm = arm;
        return root;
    }

    Transform BuildDumbbell()
    {
        var root = new GameObject("Dumbbell").transform;
        root.SetParent(transform, false);
        root.localPosition = new Vector3(0.1f, 0.03f, 0);
        var grey = new Color(0.35f, 0.35f, 0.4f);
        Part(PrimitiveType.Cylinder, root, Vector3.zero, new Vector3(0.012f, 0.04f, 0.012f), new Color(0.7f, 0.7f, 0.75f)).localRotation = Quaternion.Euler(0, 0, 90);
        Part(PrimitiveType.Cylinder, root, new Vector3(-0.04f, 0, 0), new Vector3(0.04f, 0.008f, 0.04f), grey).localRotation = Quaternion.Euler(0, 0, 90);
        Part(PrimitiveType.Cylinder, root, new Vector3(0.04f, 0, 0), new Vector3(0.04f, 0.008f, 0.04f), grey).localRotation = Quaternion.Euler(0, 0, 90);
        return root;
    }

    TextMesh BuildBoard()
    {
        var go = new GameObject("RepBoard");
        go.transform.SetParent(transform, false);
        go.transform.localPosition = new Vector3(0, 0.3f, 0);
        var t = go.AddComponent<TextMesh>();
        t.anchor = TextAnchor.MiddleCenter;
        t.alignment = TextAlignment.Center;
        t.characterSize = 0.01f;
        t.fontSize = 64;
        return t;
    }
}
