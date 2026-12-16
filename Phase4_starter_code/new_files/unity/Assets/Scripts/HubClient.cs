// HubClient: connects the AR app (second laptop) to the engine's socket hub (engine/hub.py) over
// Wi-Fi, as one more part with the role "unity". Every event the phone receives arrives here too:
// rep, gesture, hand, object, action, emotion, profile:loaded...
// The socket is read on a background thread (Unity's API is main-thread only), so lines are queued
// and handed out in Update().
using System;
using System.Collections.Concurrent;
using System.IO;
using System.Net.Sockets;
using System.Text;
using System.Threading;
using UnityEngine;

[Serializable]
public class GymEvent
{
    public string type;     // rep, gesture, hand, object, action, emotion, face:id, profile:loaded, ...
    public string g;        // gesture: thumbsUp, thumbsDown, palm, point, swipeL, swipeR
    public string src;      // "object" when the gesture was made with the tracked object
    public float x, y;      // hand / object / gaze position, 0..1 in the camera frame
    public string shape;    // hand: the MediaPipe gesture label, or "object"
    public string move;     // rep / action: the DollarPy classification
    public string source;   // action: "object" or "skeleton"
    public float score;
    public string label;    // emotion label, or object class
    public string name;     // face:id, profile:loaded
    public string kind;     // fault kind
    public string exercise; // move (wrong exercise)
}

[Serializable]
class HubMessage
{
    public string kind;     // "event", "screen", "mode"
    public GymEvent @event; // JSON field "event"
    public string id;       // screen id
    public string technique;
}

public class HubClient : MonoBehaviour
{
    [Tooltip("The Mac's Wi-Fi IP address, printed by engine/hub.py when it starts")]
    public string host = "192.168.1.10";
    public int port = 9000;

    public static event Action<GymEvent> OnEvent;
    public static event Action<string> OnScreen;
    public static bool Connected { get; private set; }

    readonly ConcurrentQueue<string> lines = new ConcurrentQueue<string>();
    Thread reader;
    volatile bool running;
    TcpClient client;

    void Start()
    {
        running = true;
        reader = new Thread(ReadLoop) { IsBackground = true };
        reader.Start();
    }

    void ReadLoop()
    {
        while (running)
        {
            try
            {
                client = new TcpClient(host, port);
                var stream = client.GetStream();
                var hello = Encoding.UTF8.GetBytes("{\"kind\":\"hello\",\"role\":\"unity\"}\n");
                stream.Write(hello, 0, hello.Length);
                Connected = true;
                Debug.Log($"HubClient: connected to {host}:{port}");
                using (var r = new StreamReader(stream, Encoding.UTF8))
                {
                    string line;
                    while (running && (line = r.ReadLine()) != null) lines.Enqueue(line);
                }
            }
            catch (Exception e)
            {
                Debug.Log($"HubClient: {e.Message}; retrying in 2 s");
            }
            Connected = false;
            client?.Close();
            Thread.Sleep(2000);
        }
    }

    void Update()
    {
        // At most 100 messages a frame, so a burst can never freeze the app.
        for (int n = 0; n < 100 && lines.TryDequeue(out var line); n++)
        {
            HubMessage msg;
            try { msg = JsonUtility.FromJson<HubMessage>(line); }
            catch { continue; }
            if (msg == null) continue;
            if (msg.kind == "event" && msg.@event != null) OnEvent?.Invoke(msg.@event);
            else if (msg.kind == "screen") OnScreen?.Invoke(msg.id);
        }
    }

    void OnDestroy()
    {
        running = false;
        client?.Close();
    }
}
