#nullable enable
using System;
using System.Collections.Generic;
using System.Threading.Tasks;

namespace UnityEngine
{
    [AttributeUsage(AttributeTargets.Field, AllowMultiple = true)]
    public sealed class HeaderAttribute : Attribute
    {
        public string Header { get; }
        public HeaderAttribute(string header) => Header = header;
    }

    [AttributeUsage(AttributeTargets.Field)]
    public sealed class SerializeField : Attribute { }

    [AttributeUsage(AttributeTargets.Field)]
    public sealed class TooltipAttribute : Attribute
    {
        public string Tooltip { get; }
        public TooltipAttribute(string tooltip) => Tooltip = tooltip;
    }

    public enum FindObjectsSortMode
    {
        None = 0,
        InstanceID = 1
    }

    public enum PrimitiveType
    {
        Sphere = 0,
        Capsule = 1,
        Cylinder = 2,
        Cube = 3,
        Plane = 4,
        Quad = 5
    }

    public enum Space
    {
        World = 0,
        Self = 1
    }

    public enum CameraClearFlags
    {
        Skybox = 1,
        Color = 2,
        SolidColor = 2,
        Depth = 3,
        Nothing = 4
    }

    public enum RenderMode
    {
        ScreenSpaceOverlay = 0,
        ScreenSpaceCamera = 1,
        WorldSpace = 2
    }

    public enum LightType
    {
        Spot = 0,
        Directional = 1,
        Point = 2,
        Area = 3
    }

    public enum RuntimePlatform
    {
        OSXEditor = 0,
        WindowsPlayer = 2,
        WindowsEditor = 7,
        Android = 11,
        LinuxEditor = 16,
        WebGLPlayer = 17
    }

    public class Object
    {
        public string name { get; set; } = string.Empty;

        public static T Instantiate<T>(T original) where T : Object => original;
        public static T Instantiate<T>(T original, Transform? parent) where T : Object => original;
        public static void Destroy(Object? obj) { }
        public static void DestroyImmediate(Object? obj) { }
        public static T? FindFirstObjectByType<T>() where T : Object => null;
        public static T[] FindObjectsByType<T>(FindObjectsSortMode sortMode) where T : Object => Array.Empty<T>();
    }

    public struct Vector2
    {
        public float x;
        public float y;

        public Vector2(float x, float y)
        {
            this.x = x;
            this.y = y;
        }

        public static Vector2 zero => new Vector2(0f, 0f);
        public static Vector2 one => new Vector2(1f, 1f);
        public static Vector2 right => new Vector2(1f, 0f);
        public static Vector2 up => new Vector2(0f, 1f);

        public float sqrMagnitude => (x * x) + (y * y);
        public float magnitude => (float)Math.Sqrt(sqrMagnitude);
        public Vector2 normalized
        {
            get
            {
                float m = magnitude;
                return m > 1e-5f ? new Vector2(x / m, y / m) : zero;
            }
        }

        public void Normalize()
        {
            float m = magnitude;
            if (m > 1e-5f)
            {
                x /= m;
                y /= m;
            }
            else
            {
                x = 0f;
                y = 0f;
            }
        }
    }

    public struct Vector3
    {
        public float x;
        public float y;
        public float z;

        public Vector3(float x, float y, float z)
        {
            this.x = x;
            this.y = y;
            this.z = z;
        }

        public static Vector3 zero => new Vector3(0f, 0f, 0f);
        public static Vector3 one => new Vector3(1f, 1f, 1f);
        public static Vector3 up => new Vector3(0f, 1f, 0f);
        public static Vector3 down => new Vector3(0f, -1f, 0f);
        public static Vector3 right => new Vector3(1f, 0f, 0f);
        public static Vector3 left => new Vector3(-1f, 0f, 0f);
        public static Vector3 forward => new Vector3(0f, 0f, 1f);
        public static Vector3 back => new Vector3(0f, 0f, -1f);

        public float sqrMagnitude => (x * x) + (y * y) + (z * z);
        public float magnitude => (float)Math.Sqrt(sqrMagnitude);
        public Vector3 normalized
        {
            get
            {
                float m = magnitude;
                return m > 1e-5f ? new Vector3(x / m, y / m, z / m) : zero;
            }
        }

        public static float Dot(Vector3 a, Vector3 b) => (a.x * b.x) + (a.y * b.y) + (a.z * b.z);
        public static float Distance(Vector3 a, Vector3 b) => (a - b).magnitude;

        public static float Angle(Vector3 from, Vector3 to)
        {
            float denom = (float)Math.Sqrt(from.sqrMagnitude * to.sqrMagnitude);
            if (denom < 1e-15f)
            {
                return 0f;
            }

            float dot = Mathf.Clamp(Dot(from, to) / denom, -1f, 1f);
            return (float)Math.Acos(dot) * Mathf.Rad2Deg;
        }

        public static Vector3 Lerp(Vector3 a, Vector3 b, float t)
        {
            float c = Mathf.Clamp01(t);
            return new Vector3(a.x + ((b.x - a.x) * c), a.y + ((b.y - a.y) * c), a.z + ((b.z - a.z) * c));
        }

        public static Vector3 ClampMagnitude(Vector3 vector, float maxLength)
        {
            float sqr = vector.sqrMagnitude;
            if (sqr > maxLength * maxLength)
            {
                return vector.normalized * maxLength;
            }
            return vector;
        }

        public static Vector3 ProjectOnPlane(Vector3 vector, Vector3 planeNormal)
        {
            float sqrMag = Dot(planeNormal, planeNormal);
            if (sqrMag < 1e-5f)
            {
                return vector;
            }
            float dot = Dot(vector, planeNormal);
            return vector - (planeNormal * (dot / sqrMag));
        }

        public static Vector3 operator +(Vector3 a, Vector3 b) => new Vector3(a.x + b.x, a.y + b.y, a.z + b.z);
        public static Vector3 operator -(Vector3 a, Vector3 b) => new Vector3(a.x - b.x, a.y - b.y, a.z - b.z);
        public static Vector3 operator -(Vector3 a) => new Vector3(-a.x, -a.y, -a.z);
        public static Vector3 operator *(Vector3 a, float d) => new Vector3(a.x * d, a.y * d, a.z * d);
        public static Vector3 operator *(float d, Vector3 a) => new Vector3(a.x * d, a.y * d, a.z * d);
        public static Vector3 operator /(Vector3 a, float d) => new Vector3(a.x / d, a.y / d, a.z / d);
    }

    public struct Quaternion
    {
        public float x;
        public float y;
        public float z;
        public float w;

        public Quaternion(float x, float y, float z, float w)
        {
            this.x = x;
            this.y = y;
            this.z = z;
            this.w = w;
        }

        public static Quaternion identity => new Quaternion(0f, 0f, 0f, 1f);
        public static Quaternion Euler(float x, float y, float z) => identity;
        public static Quaternion LookRotation(Vector3 forward) => identity;
        public static Quaternion LookRotation(Vector3 forward, Vector3 upwards) => identity;
        public static Quaternion Inverse(Quaternion rotation) => new Quaternion(-rotation.x, -rotation.y, -rotation.z, rotation.w);

        public static Quaternion operator *(Quaternion lhs, Quaternion rhs) => identity;
        public static Vector3 operator *(Quaternion rotation, Vector3 point) => point;
    }

    public struct Color
    {
        public float r;
        public float g;
        public float b;
        public float a;

        public Color(float r, float g, float b, float a = 1f)
        {
            this.r = r;
            this.g = g;
            this.b = b;
            this.a = a;
        }

        public static Color white => new Color(1f, 1f, 1f, 1f);
        public static Color black => new Color(0f, 0f, 0f, 1f);
        public static Color clear => new Color(0f, 0f, 0f, 0f);
    }

    public static class Mathf
    {
        public const float PI = (float)Math.PI;
        public const float Deg2Rad = PI / 180f;
        public const float Rad2Deg = 180f / PI;

        public static float Abs(float f) => Math.Abs(f);
        public static float Atan2(float y, float x) => (float)Math.Atan2(y, x);
        public static float Cos(float f) => (float)Math.Cos(f);
        public static float Sin(float f) => (float)Math.Sin(f);
        public static float Exp(float power) => (float)Math.Exp(power);
        public static float Clamp(float value, float min, float max) => value < min ? min : (value > max ? max : value);
        public static int Clamp(int value, int min, int max) => value < min ? min : (value > max ? max : value);
        public static float Clamp01(float value) => Clamp(value, 0f, 1f);
        public static float Lerp(float a, float b, float t) => a + ((b - a) * Clamp01(t));
        public static float Max(float a, float b) => Math.Max(a, b);
        public static int Max(int a, int b) => Math.Max(a, b);
        public static float Min(float a, float b) => Math.Min(a, b);
        public static int Min(int a, int b) => Math.Min(a, b);
        public static int FloorToInt(float f) => (int)Math.Floor(f);

        public static float DeltaAngle(float current, float target)
        {
            float delta = (target - current) % 360f;
            if (delta > 180f) delta -= 360f;
            if (delta < -180f) delta += 360f;
            return delta;
        }
    }

    public static class Time
    {
        public static float deltaTime => 0.016f;
        public static float realtimeSinceStartup => 0f;
        public static double realtimeSinceStartupAsDouble => 0.0;
    }

    public static class SystemInfo
    {
        public static string deviceModel { get; set; } = "Meta Quest 3";
    }

    public static class Application
    {
        public static bool isBatchMode { get; set; }
        public static RuntimePlatform platform => RuntimePlatform.WindowsEditor;
        public static bool isEditor => true;
        public static string dataPath => string.Empty;
    }

    public static class Debug
    {
        public static void Log(object message) { }
        public static void LogWarning(object message) { }
        public static void LogError(object message) { }
    }

    public static class PlayerPrefs
    {
        private static readonly Dictionary<string, object> Store = new Dictionary<string, object>(StringComparer.Ordinal);
        public static bool HasKey(string key) => Store.ContainsKey(key);
        public static string GetString(string key, string defaultValue = "") => Store.TryGetValue(key, out object? v) && v is string s ? s : defaultValue;
        public static void SetString(string key, string value) => Store[key] = value;
        public static int GetInt(string key, int defaultValue = 0) => Store.TryGetValue(key, out object? v) && v is int i ? i : defaultValue;
        public static void SetInt(string key, int value) => Store[key] = value;
        public static void Save() { }
    }

    public class Component : Object
    {
        public GameObject gameObject { get; internal set; } = null!;
        public Transform transform => gameObject.transform;
        public string tag
        {
            get => gameObject.tag;
            set => gameObject.tag = value;
        }

        public T? GetComponent<T>() where T : class => gameObject.GetComponent<T>();
        public T? GetComponentInParent<T>() where T : class => gameObject.GetComponentInParent<T>();
        public T? GetComponentInChildren<T>() where T : class => gameObject.GetComponentInChildren<T>();
        public T[] GetComponentsInChildren<T>() where T : class => Array.Empty<T>();
    }

    public class Behaviour : Component
    {
        public bool enabled { get; set; } = true;
        public bool isActiveAndEnabled => enabled && gameObject.activeInHierarchy;
    }

    public class MonoBehaviour : Behaviour
    {
        public void Invoke(string methodName, float time) { }
        public void CancelInvoke(string methodName) { }
        public void CancelInvoke() { }
    }

    public class GameObject : Object
    {
        private readonly List<Component> _components = new List<Component>();

        public GameObject() : this("GameObject") { }

        public GameObject(string name)
        {
            this.name = name;
            transform = new Transform { gameObject = this };
            _components.Add(transform);
        }

        public Transform transform { get; }
        public string tag { get; set; } = "Untagged";
        public bool activeSelf { get; private set; } = true;
        public bool activeInHierarchy => activeSelf;

        public void SetActive(bool value) => activeSelf = value;

        public T AddComponent<T>() where T : Component, new()
        {
            var c = new T { gameObject = this };
            _components.Add(c);
            return c;
        }

        public T? GetComponent<T>() where T : class
        {
            for (int i = 0; i < _components.Count; i++)
            {
                if (_components[i] is T match)
                {
                    return match;
                }
            }
            return null;
        }

        public T? GetComponentInParent<T>() where T : class => GetComponent<T>();
        public T? GetComponentInChildren<T>() where T : class => GetComponent<T>();

        public static GameObject CreatePrimitive(PrimitiveType type)
        {
            var go = new GameObject(type.ToString());
            go.AddComponent<MeshRenderer>();
            return go;
        }
    }

    public class Transform : Component
    {
        public Vector3 position { get; set; }
        public Vector3 localPosition { get; set; }
        public Quaternion rotation { get; set; } = Quaternion.identity;
        public Quaternion localRotation { get; set; } = Quaternion.identity;
        public Vector3 localScale { get; set; } = Vector3.one;
        public Vector3 localEulerAngles { get; set; }
        public Vector3 forward { get; set; } = Vector3.forward;
        public Vector3 up { get; set; } = Vector3.up;
        public Vector3 right { get; set; } = Vector3.right;
        public Transform? parent { get; set; }

        public void SetParent(Transform? newParent, bool worldPositionStays = true) => parent = newParent;
        public Vector3 TransformPoint(Vector3 point) => position + point;
        public Vector3 InverseTransformPoint(Vector3 point) => point - position;
        public Vector3 TransformDirection(Vector3 direction) => direction;
        public Vector3 InverseTransformDirection(Vector3 direction) => direction;
        public void Rotate(Vector3 eulers, Space relativeTo = Space.Self) { }
    }

    public class RectTransform : Transform
    {
        public Vector2 sizeDelta { get; set; }
        public Vector2 anchoredPosition { get; set; }
        public Vector2 anchorMin { get; set; }
        public Vector2 anchorMax { get; set; }
        public Vector2 pivot { get; set; }
    }

    public class Camera : Behaviour
    {
        public static Camera? main { get; set; }
        public CameraClearFlags clearFlags { get; set; } = CameraClearFlags.SolidColor;
        public Color backgroundColor { get; set; } = Color.clear;
        public bool allowHDR { get; set; }
        public float nearClipPlane { get; set; } = 0.05f;
        public float farClipPlane { get; set; } = 100f;
    }

    public class AudioListener : Behaviour { }

    public class Light : Behaviour
    {
        public LightType type { get; set; } = LightType.Directional;
        public float intensity { get; set; } = 1f;
        public Color color { get; set; } = Color.white;
    }

    public class Shader : Object
    {
        public static int PropertyToID(string name) => name.GetHashCode();
        public static Shader? Find(string name) => new Shader { name = name };
    }

    public class Material : Object
    {
        public Material(Shader? shader)
        {
            this.shader = shader;
        }

        public Shader? shader { get; set; }
        public Color color { get; set; } = Color.white;
        public void SetColor(string name, Color value) { }
        public void SetFloat(string name, float value) { }
    }

    public sealed class MaterialPropertyBlock
    {
        public void SetColor(int nameID, Color value) { }
        public void SetFloat(int nameID, float value) { }
    }

    public class Renderer : Component
    {
        public bool enabled { get; set; } = true;
        public Material material { get; set; } = new Material(null);
        public Material sharedMaterial { get; set; } = new Material(null);
        public void GetPropertyBlock(MaterialPropertyBlock properties) { }
        public void SetPropertyBlock(MaterialPropertyBlock properties) { }
    }

    public class MeshRenderer : Renderer { }

    public class LineRenderer : Renderer
    {
        public bool useWorldSpace { get; set; }
        public int positionCount { get; set; }
        public float startWidth { get; set; }
        public float endWidth { get; set; }
        public Color startColor { get; set; } = Color.white;
        public Color endColor { get; set; } = Color.white;
        public void SetPosition(int index, Vector3 position) { }
    }

    public class Collider : Component { }

    public class AudioClip : Object
    {
        public static AudioClip Create(string name, int lengthSamples, int channels, int frequency, bool stream)
            => new AudioClip { name = name };
        public bool SetData(float[] data, int offsetSamples) => true;
    }

    public class AudioSource : Behaviour
    {
        public float spatialBlend { get; set; }
        public bool playOnAwake { get; set; }
        public float minDistance { get; set; } = 1f;
        public float maxDistance { get; set; } = 500f;
        public float pitch { get; set; } = 1f;
        public void PlayOneShot(AudioClip clip, float volumeScale = 1f) { }
    }

    public class Canvas : Behaviour
    {
        public RenderMode renderMode { get; set; } = RenderMode.WorldSpace;
        public Camera? worldCamera { get; set; }
    }
}

namespace UnityEngine.Rendering
{
    public enum GraphicsDeviceType
    {
        OpenGLES3 = 11,
        Vulkan = 21
    }
}

namespace UnityEngine.Events
{
    public delegate void UnityAction();

    public class UnityEvent
    {
        private readonly List<UnityAction> _listeners = new List<UnityAction>();
        public void AddListener(UnityAction call) => _listeners.Add(call);
        public void RemoveListener(UnityAction call) => _listeners.Remove(call);
        public void Invoke()
        {
            for (int i = 0; i < _listeners.Count; i++)
            {
                _listeners[i]();
            }
        }
    }
}

namespace UnityEngine.UI
{
    public class Selectable : Behaviour
    {
        public bool interactable { get; set; } = true;
    }

    public class Button : Selectable
    {
        public sealed class ButtonClickedEvent : Events.UnityEvent { }
        public ButtonClickedEvent onClick { get; } = new ButtonClickedEvent();
    }

    public class Graphic : Behaviour
    {
        public Color color { get; set; } = Color.white;
        public Material? material { get; set; }
    }

    public class Image : Graphic
    {
        public enum Type { Simple = 0, Sliced = 1, Tiled = 2, Filled = 3 }
        public enum FillMethod { Horizontal = 0, Vertical = 1, Radial90 = 2, Radial180 = 3, Radial360 = 4 }

        public Type type { get; set; } = Type.Simple;
        public FillMethod fillMethod { get; set; } = FillMethod.Radial360;
        public float fillAmount { get; set; } = 1f;
    }

    public class CanvasScaler : Behaviour { }
    public class GraphicRaycaster : Behaviour { }

    public class GridLayoutGroup : Behaviour
    {
        public Vector2 cellSize { get; set; }
        public Vector2 spacing { get; set; }
    }
}

namespace UnityEngine.XR
{
    public enum XRNode
    {
        LeftEye = 0,
        RightEye = 1,
        CenterEye = 2,
        Head = 3,
        LeftHand = 4,
        RightHand = 5
    }

    public readonly struct InputFeatureUsage<T>
    {
        public string Name { get; }
        public InputFeatureUsage(string name) => Name = name;
    }

    public static class CommonUsages
    {
        public static readonly InputFeatureUsage<bool> menuButton = new InputFeatureUsage<bool>("MenuButton");
        public static readonly InputFeatureUsage<bool> triggerButton = new InputFeatureUsage<bool>("TriggerButton");
        public static readonly InputFeatureUsage<Vector2> primary2DAxis = new InputFeatureUsage<Vector2>("Primary2DAxis");
    }

    public struct InputDevice
    {
        public bool isValid => false;
        public bool TryGetFeatureValue(InputFeatureUsage<bool> usage, out bool value)
        {
            value = false;
            return false;
        }

        public bool TryGetFeatureValue(InputFeatureUsage<Vector2> usage, out Vector2 value)
        {
            value = Vector2.zero;
            return false;
        }

        public bool SendHapticImpulse(uint channel, float amplitude, float duration = 1.0f) => false;
    }

    public static class InputDevices
    {
        public static InputDevice GetDeviceAtXRNode(XRNode node) => default;
    }
}

namespace UnityEngine.Networking
{
    public class CertificateHandler
    {
        protected virtual bool ValidateCertificate(byte[] certificateData) => false;
        public void Dispose() { }
    }

    public class DownloadHandler
    {
        public string text { get; protected set; } = string.Empty;
    }

    public class UnityWebRequest : IDisposable
    {
        public enum Result
        {
            InProgress = 0,
            Success = 1,
            ConnectionError = 2,
            ProtocolError = 3,
            DataProcessingError = 4
        }

        public string url { get; set; } = string.Empty;
        public string method { get; set; } = "GET";
        public Result result { get; private set; } = Result.Success;
        public string error { get; private set; } = string.Empty;
        public long responseCode { get; private set; } = 200;
        public CertificateHandler? certificateHandler { get; set; }
        public DownloadHandler? downloadHandler { get; set; }

        public UnityWebRequest(string url, string method)
        {
            this.url = url;
            this.method = method;
        }

        public static UnityWebRequest Get(string uri) => new UnityWebRequest(uri, "GET");
        public static UnityWebRequest Delete(string uri) => new UnityWebRequest(uri, "DELETE");
        public void SetRequestHeader(string name, string value) { }
        public void Dispose() { }
    }
}

namespace UnityEngine.Android
{
    public sealed class PermissionCallbacks
    {
        public event Action<string>? PermissionGranted;
        public event Action<string>? PermissionDenied;
        public event Action<string>? PermissionDeniedAndDontAskAgain;

        internal void InvokeGranted(string permission) => PermissionGranted?.Invoke(permission);
        internal void InvokeDenied(string permission) => PermissionDenied?.Invoke(permission);
        internal void InvokeDeniedForever(string permission) => PermissionDeniedAndDontAskAgain?.Invoke(permission);
    }

    public static class Permission
    {
        public static bool HasUserAuthorizedPermission(string permission) => true;
        public static void RequestUserPermission(string permission, PermissionCallbacks? callbacks = null)
            => callbacks?.InvokeGranted(permission);
    }
}

namespace UnityEngine.SceneManagement
{
    public struct Scene
    {
        public string name { get; set; }
        public string path { get; set; }
        public bool isLoaded { get; set; }
    }
}

namespace TMPro
{
    public enum TextAlignmentOptions
    {
        Left = 257,
        Center = 258,
        Right = 260
    }

    public class TMP_Text : UnityEngine.UI.Graphic
    {
        public string text { get; set; } = string.Empty;
        public float fontSize { get; set; } = 16f;
        public TextAlignmentOptions alignment { get; set; } = TextAlignmentOptions.Center;
    }

    public class TextMeshProUGUI : TMP_Text { }

    public class TMP_InputField : UnityEngine.UI.Selectable
    {
        public string text { get; set; } = string.Empty;
        public TMP_Text? textComponent { get; set; }
        public TMP_Text? placeholder { get; set; }
        public int characterLimit { get; set; }
    }
}

namespace UnityEngine
{
    public class ScriptableObject : UnityEngine.Object
    {
        public static T CreateInstance<T>() where T : ScriptableObject
            => (T)System.Activator.CreateInstance(typeof(T))!;

        public static ScriptableObject CreateInstance(System.Type type)
            => (ScriptableObject)System.Activator.CreateInstance(type)!;
    }

    public static class QualitySettings
    {
        public static UnityEngine.Rendering.RenderPipelineAsset? renderPipeline { get; set; }
    }
}

namespace UnityEngine.Rendering
{
    public abstract class RenderPipelineAsset : UnityEngine.ScriptableObject { }

    public static class GraphicsSettings
    {
        public static RenderPipelineAsset? defaultRenderPipeline { get; set; }
    }
}

namespace UnityEngine.Rendering.Universal
{
    public class ScriptableRendererData : UnityEngine.ScriptableObject { }

    public class UniversalRendererData : ScriptableRendererData { }

    public class UniversalRenderPipelineAsset : UnityEngine.Rendering.RenderPipelineAsset
    {
        public bool supportsHDR { get; set; }

        public static UniversalRenderPipelineAsset Create(ScriptableRendererData? defaultRendererData = null)
            => new UniversalRenderPipelineAsset();
    }
}

namespace UnityEngine.XR.Management
{
    public sealed class XRManagerSettings : UnityEngine.ScriptableObject { }

    public sealed class XRGeneralSettings : UnityEngine.ScriptableObject
    {
        public const string k_SettingsKey = "com.unity.xr.management.loader_settings";
        public XRManagerSettings? Manager { get; set; }
        public bool InitManagerOnStart { get; set; } = true;
    }
}

namespace UnityEditor.XR.Management
{
    public sealed class XRGeneralSettingsPerBuildTarget : UnityEngine.ScriptableObject
    {
        private readonly System.Collections.Generic.Dictionary<UnityEditor.BuildTargetGroup, UnityEngine.XR.Management.XRGeneralSettings> _settings =
            new System.Collections.Generic.Dictionary<UnityEditor.BuildTargetGroup, UnityEngine.XR.Management.XRGeneralSettings>();

        public UnityEngine.XR.Management.XRGeneralSettings? SettingsForBuildTarget(UnityEditor.BuildTargetGroup buildTargetGroup)
            => _settings.TryGetValue(buildTargetGroup, out UnityEngine.XR.Management.XRGeneralSettings? settings)
                ? settings
                : null;

        public void SetSettingsForBuildTarget(
            UnityEditor.BuildTargetGroup buildTargetGroup,
            UnityEngine.XR.Management.XRGeneralSettings settings)
            => _settings[buildTargetGroup] = settings;

        public bool HasSettingsForBuildTarget(UnityEditor.BuildTargetGroup buildTargetGroup)
            => _settings.ContainsKey(buildTargetGroup);
    }
}

namespace UnityEditor.XR.Management.Metadata
{
    public static class XRPackageMetadataStore
    {
        public static bool AssignLoader(
            UnityEngine.XR.Management.XRManagerSettings? manager,
            string loaderTypeName,
            UnityEditor.BuildTargetGroup buildTargetGroup)
            => manager != null && !string.IsNullOrWhiteSpace(loaderTypeName);
    }
}

namespace UnityEditor.Build
{
    public readonly struct NamedBuildTarget
    {
        public string TargetName { get; }
        private NamedBuildTarget(string targetName) => TargetName = targetName;

        public static readonly NamedBuildTarget Android = new NamedBuildTarget("Android");
        public static readonly NamedBuildTarget Standalone = new NamedBuildTarget("Standalone");
    }
}

namespace UnityEditor.Build.Reporting
{
    public enum BuildResult
    {
        Unknown = 0,
        Succeeded = 1,
        Failed = 2,
        Cancelled = 3
    }

    public struct BuildSummary
    {
        public BuildResult result { get; set; }
        public string? outputPath { get; set; }
        public ulong totalSize { get; set; }
        public int totalErrors { get; set; }
        public int totalWarnings { get; set; }
        public UnityEditor.BuildTarget platform { get; set; }
        public UnityEditor.BuildTargetGroup platformGroup { get; set; }
    }

    public sealed class BuildReport
    {
        public BuildSummary summary { get; set; }
    }
}

namespace UnityEditor
{
    [AttributeUsage(AttributeTargets.Method, AllowMultiple = true)]
    public sealed class MenuItem : Attribute
    {
        public MenuItem(string itemName, bool isValidateFunction = false, int priority = 1000) { }
    }

    public static class EditorApplication
    {
        public static void Exit(int returnValue) { }
    }

    public static class EditorBuildSettings
    {
        private static readonly System.Collections.Generic.Dictionary<string, UnityEngine.Object> _configObjects =
            new System.Collections.Generic.Dictionary<string, UnityEngine.Object>();

        public static bool TryGetConfigObject<T>(string name, out T value) where T : UnityEngine.Object
        {
            if (_configObjects.TryGetValue(name, out UnityEngine.Object? obj) && obj is T typed)
            {
                value = typed;
                return true;
            }

            value = default!;
            return false;
        }

        public static void AddConfigObject(string name, UnityEngine.Object obj, bool overwrite)
        {
            if (overwrite || !_configObjects.ContainsKey(name))
            {
                _configObjects[name] = obj;
            }
        }
    }

    public enum BuildTarget
    {
        StandaloneWindows64 = 19,
        Android = 13,
        iOS = 9,
        WebGL = 20
    }

    public enum BuildTargetGroup
    {
        Unknown = 0,
        Standalone = 1,
        iOS = 4,
        Android = 7,
        WebGL = 13
    }

    [Flags]
    public enum BuildOptions
    {
        None = 0,
        Development = 1,
        AutoRunPlayer = 4,
        ShowBuiltPlayer = 8,
        AllowDebugging = 512,
        CompressWithLz4 = 262144,
        CompressWithLz4HC = 524288
    }

    public enum StereoRenderingPath
    {
        MultiPass = 0,
        SinglePass = 1,
        Instancing = 2
    }

    public struct BuildPlayerOptions
    {
        public string[]? scenes { get; set; }
        public string? locationPathName { get; set; }
        public string? assetBundleManifestPath { get; set; }
        public BuildTargetGroup targetGroup { get; set; }
        public BuildTarget target { get; set; }
        public int subtarget { get; set; }
        public BuildOptions options { get; set; }
        public string[]? extraScriptingDefines { get; set; }
    }

    public static class BuildPipeline
    {
        public static UnityEditor.Build.Reporting.BuildReport BuildPlayer(BuildPlayerOptions buildPlayerOptions)
            => new UnityEditor.Build.Reporting.BuildReport
            {
                summary = new UnityEditor.Build.Reporting.BuildSummary
                {
                    result = UnityEditor.Build.Reporting.BuildResult.Succeeded,
                    outputPath = buildPlayerOptions.locationPathName ?? string.Empty,
                    platform = buildPlayerOptions.target,
                    platformGroup = buildPlayerOptions.targetGroup
                }
            };

        public static UnityEditor.Build.Reporting.BuildReport BuildPlayer(
            string[] levels,
            string locationPathName,
            BuildTarget target,
            BuildOptions options)
            => BuildPlayer(new BuildPlayerOptions
            {
                scenes = levels,
                locationPathName = locationPathName,
                target = target,
                options = options
            });
    }

    public enum ColorSpace
    {
        Uninitialized = -1,
        Gamma = 0,
        Linear = 1
    }

    public enum ScriptingImplementation
    {
        Mono2x = 0,
        IL2CPP = 1
    }

    [Flags]
    public enum AndroidArchitecture
    {
        None = 0,
        ARMv7 = 1,
        ARM64 = 2,
        All = ARMv7 | ARM64
    }

    public enum AndroidSdkVersions
    {
        AndroidApiLevelAuto = 0,
        AndroidApiLevel28 = 28,
        AndroidApiLevel29 = 29,
        AndroidApiLevel30 = 30,
        AndroidApiLevel31 = 31,
        AndroidApiLevel32 = 32,
        AndroidApiLevel33 = 33,
        AndroidApiLevel34 = 34
    }

    public sealed class SerializedProperty
    {
        public UnityEngine.Object? objectReferenceValue { get; set; }
        public string stringValue { get; set; } = string.Empty;
        public bool boolValue { get; set; }
        public int intValue { get; set; }
        public float floatValue { get; set; }
        public UnityEngine.Vector3 vector3Value { get; set; }
        public int arraySize { get; set; }
        public SerializedProperty GetArrayElementAtIndex(int index) => new SerializedProperty();
    }

    public sealed class SerializedObject
    {
        public SerializedObject(UnityEngine.Object obj) { }
        public SerializedProperty? FindProperty(string propertyPath) => new SerializedProperty();
        public void Update() { }
        public bool ApplyModifiedProperties() => true;
        public bool ApplyModifiedPropertiesWithoutUndo() => true;
    }

    public static class AssetDatabase
    {
        public static bool IsValidFolder(string path) => true;
        public static string CreateFolder(string parentFolder, string newFolderName) => parentFolder + "/" + newFolderName;
        public static T? LoadAssetAtPath<T>(string assetPath) where T : UnityEngine.Object => null;
        public static void CreateAsset(UnityEngine.Object asset, string path) { }
        public static void SaveAssets() { }
        public static void Refresh() { }
        public static void ImportPackage(string packagePath, bool interactive) { }
    }

    public static class EditorUtility
    {
        public static void SetDirty(UnityEngine.Object target) { }
        public static bool DisplayDialog(string title, string message, string ok, string? cancel = null) => true;
    }

    public static class EditorUserBuildSettings
    {
        public static BuildTarget activeBuildTarget { get; set; } = BuildTarget.Android;

        public static bool SwitchActiveBuildTarget(BuildTargetGroup targetGroup, BuildTarget target)
        {
            activeBuildTarget = target;
            return true;
        }
    }

    public static class PlayerSettings
    {
        private static UnityEngine.Rendering.GraphicsDeviceType[] _androidGraphicsApis =
            new[] { UnityEngine.Rendering.GraphicsDeviceType.Vulkan };
        private static ScriptingImplementation _androidScriptingBackend = ScriptingImplementation.IL2CPP;
        private static string _androidDefines = "META_XR_SDK";

        public static ColorSpace colorSpace { get; set; } = ColorSpace.Linear;
        public static StereoRenderingPath stereoRenderingPath { get; set; } = StereoRenderingPath.Instancing;
        public static string applicationIdentifier { get; set; } = "fr.openbridge.spatialmr";

        public static UnityEngine.Rendering.GraphicsDeviceType[] GetGraphicsAPIs(BuildTarget platform)
            => _androidGraphicsApis;

        public static void SetGraphicsAPIs(BuildTarget platform, UnityEngine.Rendering.GraphicsDeviceType[] apis)
        {
            if (apis != null && apis.Length > 0)
            {
                _androidGraphicsApis = apis;
            }
        }

        public static void SetUseDefaultGraphicsAPIs(BuildTarget platform, bool automatic) { }

        public static ScriptingImplementation GetScriptingBackend(Build.NamedBuildTarget target)
            => _androidScriptingBackend;

        public static void SetScriptingBackend(Build.NamedBuildTarget target, ScriptingImplementation backend)
            => _androidScriptingBackend = backend;

        public static void SetScriptingBackend(BuildTargetGroup targetGroup, ScriptingImplementation backend)
            => _androidScriptingBackend = backend;

        public static string GetScriptingDefineSymbols(Build.NamedBuildTarget target)
            => _androidDefines;

        public static void SetScriptingDefineSymbols(Build.NamedBuildTarget target, string defines)
            => _androidDefines = defines ?? string.Empty;

        public static string GetApplicationIdentifier(Build.NamedBuildTarget target)
            => applicationIdentifier;

        public static void SetApplicationIdentifier(Build.NamedBuildTarget target, string identifier)
            => applicationIdentifier = identifier ?? string.Empty;

        public static void SetApplicationIdentifier(BuildTargetGroup targetGroup, string identifier)
            => applicationIdentifier = identifier ?? string.Empty;

        public static class Android
        {
            public static AndroidArchitecture targetArchitectures { get; set; } = AndroidArchitecture.ARM64;
            public static AndroidSdkVersions minSdkVersion { get; set; } = AndroidSdkVersions.AndroidApiLevel32;
            public static AndroidSdkVersions targetSdkVersion { get; set; } = AndroidSdkVersions.AndroidApiLevelAuto;
            public static int bundleVersionCode { get; set; } = 1;
            public static bool forceInternetPermission { get; set; } = true;
        }
    }
}

namespace UnityEditor.SceneManagement
{
    public enum NewSceneSetup
    {
        EmptyScene = 0,
        DefaultGameObjects = 1
    }

    public enum NewSceneMode
    {
        Single = 0,
        Additive = 1
    }

    public static class EditorSceneManager
    {
        public static UnityEngine.SceneManagement.Scene NewScene(NewSceneSetup setup, NewSceneMode mode = NewSceneMode.Single)
            => new UnityEngine.SceneManagement.Scene { name = "OpenBridgeSpatialMR", isLoaded = true };

        public static bool SaveScene(UnityEngine.SceneManagement.Scene scene, string dstScenePath = "", bool saveAsCopy = false)
            => true;
    }
}

// Meta XR All-in-One SDK global OVR shims
public class OVRManager : UnityEngine.MonoBehaviour
{
    public enum TrackingOrigin
    {
        EyeLevel = 0,
        FloorLevel = 1,
        Stage = 2
    }

    public enum FixedFoveatedRenderingLevel
    {
        Off = 0,
        Low = 1,
        Medium = 2,
        High = 3,
        HighTop = 4
    }

    public bool isInsightPassthroughEnabled { get; set; }
    public TrackingOrigin trackingOriginType { get; set; } = TrackingOrigin.FloorLevel;
    public static FixedFoveatedRenderingLevel fixedFoveatedRenderingLevel { get; set; } = FixedFoveatedRenderingLevel.Off;
    public static bool useDynamicFixedFoveatedRendering { get; set; }
}

public static class OVRPlugin
{
    public static float systemDisplayFrequency { get; set; } = 90f;
}

public class OVRCameraRig : UnityEngine.MonoBehaviour
{
    public UnityEngine.Transform? trackingSpace { get; set; }
    public UnityEngine.Transform? centerEyeAnchor { get; set; }
    public UnityEngine.Transform? leftHandAnchor { get; set; }
    public UnityEngine.Transform? rightHandAnchor { get; set; }
}

public class OVROverlay : UnityEngine.MonoBehaviour
{
    public enum OverlayType
    {
        None = 0,
        Underlay = 1,
        Overlay = 2
    }
}

public class OVRPassthroughLayer : UnityEngine.MonoBehaviour
{
    public bool hidden { get; set; }
    public OVROverlay.OverlayType overlayType { get; set; } = OVROverlay.OverlayType.Underlay;
}

public readonly struct OVRResult<TStatus>
{
    public bool Success { get; }
    public TStatus Status { get; }

    public OVRResult(bool success, TStatus status)
    {
        Success = success;
        Status = status;
    }
}

public class OVRSpatialAnchor : UnityEngine.MonoBehaviour
{
    public enum OperationResult
    {
        Success = 0,
        Failure = -1000
    }

    public bool Created => true;
    public Guid Uuid { get; } = Guid.NewGuid();

    public Task<OVRResult<OperationResult>> SaveAnchorAsync()
        => Task.FromResult(new OVRResult<OperationResult>(true, OperationResult.Success));

    public Task<OVRResult<OperationResult>> EraseAnchorAsync()
        => Task.FromResult(new OVRResult<OperationResult>(true, OperationResult.Success));
}

public static class OVRInput
{
    [Flags]
    public enum Button
    {
        None = 0,
        One = 1,
        Two = 2,
        Three = 4,
        Four = 8,
        Start = 256,
        PrimaryIndexTrigger = 8192
    }

    public enum Axis2D
    {
        None = 0,
        PrimaryThumbstick = 1,
        SecondaryThumbstick = 2
    }

    [Flags]
    public enum Controller
    {
        None = 0,
        LTouch = 1,
        RTouch = 2,
        Touch = 3
    }

    public static bool GetDown(Button virtualMask) => false;
    public static UnityEngine.Vector2 Get(Axis2D virtualMask) => UnityEngine.Vector2.zero;
    public static void SetControllerVibration(float frequency, float amplitude, Controller controllerMask) { }
}

namespace Meta.XR.EnvironmentDepth
{
    public enum OcclusionShadersMode
    {
        None = 0,
        HardOcclusion = 1,
        SoftOcclusion = 2
    }

    public class EnvironmentDepthManager : UnityEngine.MonoBehaviour
    {
        public static bool IsSupported => true;
        public OcclusionShadersMode OcclusionShadersMode { get; set; } = OcclusionShadersMode.SoftOcclusion;
    }
}

namespace Meta.XR.MRUtilityKit
{
    public class MRUK : UnityEngine.MonoBehaviour
    {
        public enum SceneDataSource
        {
            Device = 0,
            Prefab = 1,
            Json = 2
        }

        public static MRUK? Instance { get; private set; }
        public SceneDataSource SceneSettingsDataSource { get; set; } = SceneDataSource.Device;
        public bool EnableWorldLock { get; set; } = true;
    }
}
