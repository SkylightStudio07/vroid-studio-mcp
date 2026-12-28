using UnityEngine;

namespace Skylight.VroidRuntime
{
    [ExecuteAlways, DisallowMultipleComponent, RequireComponent(typeof(Camera))]
    public sealed class VertexCinema : MonoBehaviour
    {
        public enum Grade { Studio, Dusk, Night }
        public Grade preset;
        [Range(0, 1)] public float strength = 1;
        Material pass;

        void OnRenderImage(RenderTexture source, RenderTexture destination)
        {
            if (!pass) {
                var shader = Resources.Load<Shader>("VertexCinema");
                if (!shader || !shader.isSupported) {
                    Graphics.Blit(source, destination);
                    return;
                }
                pass = new Material(shader) { hideFlags = HideFlags.HideAndDontSave };
            }
            pass.SetFloat("_Mode", (int)preset);
            pass.SetFloat("_Amount", Mathf.Clamp01(strength));
            Graphics.Blit(source, destination, pass, 0);
        }

        void OnDisable()
        {
            if (!pass) return;
            if (Application.isPlaying) Destroy(pass);
            else DestroyImmediate(pass);
            pass = null;
        }
    }
}
