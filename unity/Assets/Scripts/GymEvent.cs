// GymEvent.cs  (Androws, Phase IV - Unity AR)
//
// Plain data classes that JsonUtility fills from the hub's JSON lines.
// One line from the hub looks like:
//   {"kind":"event","event":{"type":"rep","move":"curl","score":0.9}}
//
// JsonUtility rules worth knowing for the TA:
//   * It matches JSON keys to PUBLIC FIELDS with the same name.
//   * Keys we did not declare (e.g. "heatmap", "returning") are simply IGNORED.
//   * Fields that are missing in the JSON keep their default value
//     (null / "" for strings, 0 for numbers), so always check before using them.
//   * The classes must be marked [Serializable].

using System;

[Serializable]
public class HubMessage
{
    public string kind;      // "event", or "screen" / "mode" (the hub sends these to every part)
    // "event" is a C# keyword, so we write @event. The field's real name is still
    // "event", so JsonUtility matches it to the "event" key in the JSON.
    public GymEvent @event;

    // Only in "screen" messages: {"kind":"screen","id":"04","exercise":"curl"}
    public string id;        // which phone screen: "00".."06", "03b" or "end"
    public string exercise;  // the exercise the user picked on screen 02
}

// One class holds the fields of ALL event types (see CONTEXT.md section 3).
// Each event only fills the fields it has; the rest stay empty.
[Serializable]
public class GymEvent
{
    public string type;        // "rep", "gesture", "hand", "object", "action", "emotion",
                               // "face:id", "profile:loaded", "move", "fault", ...

    // rep {move, score} / action {source, move, score}
    public string move;        // rep: can be null (DollarPy did not classify it)
    public float score;
    public string source;      // action: "object" or "skeleton"

    // gesture {g, src}
    public string g;           // thumbsUp, thumbsDown, palm, point (app/src/events.ts)
    public string src;         // "object" when the gesture was made with the tracked object

    // hand {x, y, shape}  and  object {label, x, y, w, h, id}
    public float x;            // 0..1 in the camera frame (object: centre of the box)
    public float y;
    public string shape;       // hand: MediaPipe label (Open_Palm, Closed_Fist, Thumb_Up...),
                               // "object" when YOLO's object is the cursor, or null
    public float w;
    public float h;
    public int id;             // YOLO track id, -1 if not tracked

    // emotion {label, score} / object {label}
    public string label;

    // face:id {name, confidence} / profile:loaded {name, ...}
    public string name;
    public float confidence;

    // move {exercise}: the user is doing a DIFFERENT exercise than the one picked
    public string exercise;

    // fault {kind}
    public string kind;
}
