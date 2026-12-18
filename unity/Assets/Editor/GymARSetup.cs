// GymARSetup.cs  (Androws, Phase IV - Unity AR)  -- EDITOR ONLY, not part of the app.
//
// Menu "Gym AR" in the Unity menu bar:
//   * Create Test Scene (no Vuforia): a scene to test HubClient + GymMirror with
//     fake_events.py, without a webcam, license or printed target. A white square
//     stands in for the printed image; GymMirror sits on an empty "ImageTarget".
//   * Use Visual Studio 2019: sets VS 2019 as the script editor (Edit > Preferences
//     > External Tools does the same by hand).
// Can also run from the command line:
//   Unity.exe -batchmode -projectPath unity -executeMethod GymARSetup.SetupAll -quit

using Unity.CodeEditor;
using UnityEditor;
using UnityEditor.SceneManagement;
using UnityEngine;

public static class GymARSetup
{
    const string ScenePath = "Assets/Scenes/GymTest.unity";
    const string VS2019 = @"C:\Program Files (x86)\Microsoft Visual Studio\2019\Community\Common7\IDE\devenv.exe";

    [MenuItem("Gym AR/Create Test Scene (no Vuforia)")]
    public static void CreateTestScene()
    {
        var scene = EditorSceneManager.NewScene(NewSceneSetup.EmptyScene, NewSceneMode.Single);

        // Camera looking down at the "paper" like the laptop webcam would.
        var cam = new GameObject("Main Camera");
        cam.tag = "MainCamera";
        var camera = cam.AddComponent<Camera>();
        camera.clearFlags = CameraClearFlags.SolidColor;
        camera.backgroundColor = new Color(0.15f, 0.17f, 0.2f);
        camera.nearClipPlane = 0.01f;
        cam.transform.position = new Vector3(0f, 0.14f, -0.32f);
        cam.transform.LookAt(new Vector3(0f, 0.07f, 0f));

        var light = new GameObject("Directional Light");
        light.AddComponent<Light>().type = LightType.Directional;
        light.transform.rotation = Quaternion.Euler(50f, -30f, 0f);

        // The hub connection (127.0.0.1 = fake_events.py on this laptop).
        var hub = new GameObject("Hub");
        hub.AddComponent<HubClient>().hubIp = "127.0.0.1";

        // Stand-in for the Vuforia Image Target: GymMirror builds everything under it.
        var target = new GameObject("ImageTarget (stand-in)");
        target.AddComponent<GymMirror>().stageSize = 0.2f;

        // White square = the printed image (0.2 x 0.2), lying flat.
        var paper = GameObject.CreatePrimitive(PrimitiveType.Quad);
        paper.name = "Paper";
        Object.DestroyImmediate(paper.GetComponent<Collider>());
        paper.transform.SetParent(target.transform, false);
        paper.transform.localRotation = Quaternion.Euler(90f, 0f, 0f);
        paper.transform.localScale = Vector3.one * 0.2f;

        System.IO.Directory.CreateDirectory("Assets/Scenes");
        EditorSceneManager.SaveScene(scene, ScenePath);
        EditorBuildSettings.scenes = new[] { new EditorBuildSettingsScene(ScenePath, true) };
        Debug.Log("GymARSetup: saved " + ScenePath);
    }

    [MenuItem("Gym AR/Use Visual Studio 2019")]
    public static void UseVisualStudio2019()
    {
        if (!System.IO.File.Exists(VS2019))
        {
            Debug.LogWarning("GymARSetup: Visual Studio 2019 not found at " + VS2019);
            return;
        }
        CodeEditor.SetExternalScriptEditor(VS2019);
        Debug.Log("GymARSetup: script editor = " + CodeEditor.CurrentEditorInstallation);
    }

    // For the command line: both of the above.
    public static void SetupAll()
    {
        UseVisualStudio2019();
        CreateTestScene();
    }
}
