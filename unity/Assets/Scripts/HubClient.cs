// HubClient.cs  (Androws, Phase IV - Unity AR)
//
// Connects Unity to the team's hub (engine/hub.py on the Mac, TCP port 9000)
// and turns every event the hub sends into a C# event that other scripts
// (GymMirror) can listen to.
//
// How it works, in 4 steps:
//   1. A BACKGROUND THREAD connects with TcpClient and sends
//      {"kind":"hello","role":"unity"}  so the hub knows who we are.
//   2. The same thread reads the socket line by line (one JSON message per line)
//      and puts each line in a thread-safe queue (ConcurrentQueue).
//   3. Update() (on Unity's MAIN thread) takes up to maxMessagesPerFrame lines
//      from the queue, parses them with JsonUtility and fires OnEvent.
//   4. If the connection fails or drops, the thread waits 2 s and tries again.
//
// Why a background thread? ReadLine() BLOCKS until a line arrives. If we did
// that in Update() the whole game would freeze. And why the queue? Unity's API
// (transforms, text, ...) may only be used from the main thread, so the
// background thread must not touch objects; it only hands the text over.
//
// Put this on an empty GameObject called "Hub" in the scene.

using System;
using System.Collections.Concurrent;
using System.IO;
using System.Net.Sockets;
using System.Text;
using System.Threading;
using UnityEngine;

public class HubClient : MonoBehaviour
{
    [Header("Hub address (the Mac's Wi-Fi IP, printed by hub.py on start)")]
    public string hubIp = "127.0.0.1";
    public int hubPort = 9000;

    [Header("Tuning")]
    public int maxMessagesPerFrame = 100;   // so a burst of messages cannot freeze a frame
    public float retrySeconds = 2f;         // wait between reconnect attempts
    public bool showDebugLabel = true;      // small status text in the corner of the screen

    // Other scripts subscribe with:  HubClient.OnEvent += MyHandler;
    public static event Action<GymEvent> OnEvent;
    // Which phone screen is showing (id) and the exercise the user picked.
    public static event Action<string, string> OnScreen;

    // True while the socket is connected. "volatile" because the background
    // thread writes it and the main thread reads it.
    private static volatile bool connected;
    public static bool Connected { get { return connected; } }

    // Lines read by the background thread, waiting for Update() to parse them.
    private readonly ConcurrentQueue<string> inbox = new ConcurrentQueue<string>();

    private Thread thread;
    private volatile bool running;
    private TcpClient tcp;                    // kept so OnDestroy can close it
    private string lastError = "";
    private string lastType = "-";
    private int eventCount = 0;

    void Start()
    {
        running = true;
        thread = new Thread(ReadLoop);
        thread.IsBackground = true;           // does not keep the app alive on quit
        thread.Start();
    }

    // ---------------------------------------------------------------------
    // BACKGROUND THREAD: connect, say hello, read lines, retry on failure.
    // No Unity API calls in here (no transform, no Debug.Log spam).
    // ---------------------------------------------------------------------
    private void ReadLoop()
    {
        while (running)
        {
            // Read the Inspector values on every attempt, so if you fix a wrong
            // IP while in Play mode, the next retry uses the new one.
            string ip = hubIp;
            int port = hubPort;
            try
            {
                tcp = new TcpClient();
                // Connect with a 3 s timeout, so a wrong IP does not hang for a minute.
                if (!tcp.ConnectAsync(ip, port).Wait(3000))
                    throw new Exception("timeout connecting to " + ip + ":" + port);

                NetworkStream stream = tcp.GetStream();

                // 1) Hello message, so the hub sends us every event.
                byte[] hello = Encoding.UTF8.GetBytes("{\"kind\":\"hello\",\"role\":\"unity\"}\n");
                stream.Write(hello, 0, hello.Length);

                connected = true;
                lastError = "";

                // 2) Read newline-delimited JSON until the hub closes the socket.
                StreamReader reader = new StreamReader(stream, Encoding.UTF8);
                string line;
                while (running && (line = reader.ReadLine()) != null)
                {
                    if (line.Length == 0) continue;
                    inbox.Enqueue(line);
                    // Safety: if the main thread is paused (e.g. Editor paused),
                    // do not let the queue grow forever; drop the oldest line.
                    string dropped;
                    while (inbox.Count > 2000) inbox.TryDequeue(out dropped);
                }
                lastError = "hub closed the connection";
            }
            catch (Exception e)
            {
                lastError = e.InnerException != null ? e.InnerException.Message : e.Message;
            }

            // 3) Clean up and retry after a pause (e.g. the hub was restarted).
            connected = false;
            try { if (tcp != null) tcp.Close(); } catch { }
            tcp = null;

            // Sleep in small steps so quitting the app is not delayed by 2 s.
            for (float t = 0; running && t < retrySeconds; t += 0.1f)
                Thread.Sleep(100);
        }
    }

    // ---------------------------------------------------------------------
    // MAIN THREAD: parse queued lines and fire OnEvent.
    // ---------------------------------------------------------------------
    void Update()
    {
        int handled = 0;
        string line;
        while (handled < maxMessagesPerFrame && inbox.TryDequeue(out line))
        {
            handled++;
            HandleLine(line);
        }
    }

    // Parses one JSON line. Public so it can also be called by hand for testing.
    public void HandleLine(string line)
    {
        HubMessage msg;
        try
        {
            msg = JsonUtility.FromJson<HubMessage>(line);
        }
        catch (Exception e)
        {
            Debug.LogWarning("HubClient: bad JSON skipped: " + e.Message);
            return;
        }

        if (msg == null) return;

        // The phone changed screen: {"kind":"screen","id":"04","exercise":"curl"}
        if (msg.kind == "screen")
        {
            if (OnScreen != null) OnScreen(msg.id, msg.exercise);
            return;
        }

        // Apart from screens we only care about events ("mode" etc. are ignored).
        if (msg.kind != "event" || msg.@event == null) return;
        if (string.IsNullOrEmpty(msg.@event.type)) return;

        eventCount++;
        lastType = msg.@event.type;

        if (OnEvent != null) OnEvent(msg.@event);
    }

    // Stop the thread when the scene/app closes.
    void OnDestroy()
    {
        running = false;
        // Closing the socket makes the blocking ReadLine() return right away.
        try { if (tcp != null) tcp.Close(); } catch { }
        if (thread != null) thread.Join(500);
        connected = false;
    }

    // Tiny status label (top-left) to check the connection on discussion day.
    void OnGUI()
    {
        if (!showDebugLabel) return;
        string status = connected
            ? "Hub: connected to " + hubIp + "  events: " + eventCount + "  last: " + lastType
            : "Hub: waiting for " + hubIp + ":" + hubPort + "  " + lastError;
        GUI.Label(new Rect(10, 10, 900, 25), status);
    }
}
