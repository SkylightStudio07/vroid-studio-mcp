using System;
using UnityEngine;
using UnityEngine.Rendering;

namespace Skylight.VroidRuntime
{
    [ExecuteAlways, DisallowMultipleComponent]
    public sealed class VertexToon : MonoBehaviour
    {
        public Camera viewCamera;
        public Light keyLight;
        [Range(0,1)] public float skin=.78f, hair=.82f, fabric=.88f;
        [Range(.4f,2)] public float softness=1;
        public Vector3 key = new(-.53f,.70f,.68f);
        public readonly int[] slots = new int[3];

        readonly Material[] passes = new Material[3];
        CommandBuffer buffer;
        Camera cameraOwner;

        public void Apply(Camera camera)
        {
            if (!camera) throw new ArgumentNullException(nameof(camera));
            if (!isActiveAndEnabled) throw new InvalidOperationException("Enable VertexToon before applying");
            if (cameraOwner!=camera || buffer==null) {
                Release();
                var shader=Resources.Load<Shader>("VertexToon");
                if (!shader || !shader.isSupported) throw new InvalidOperationException("Vertex Toon unavailable");
                try {
                    buffer=new CommandBuffer { name="Vertex Toon" };
                    for (int k=0;k<3;k++) {
                        passes[k]=new Material(shader) { hideFlags=HideFlags.HideAndDontSave };
                        passes[k].SetFloat("_Group",k);
                    }
                    foreach (var r in GetComponentsInChildren<SkinnedMeshRenderer>()) {
                        if (!r.enabled || !r.sharedMesh) continue;
                        var materials=r.sharedMaterials;
                        for (int i=0;i<Math.Min(materials.Length,r.sharedMesh.subMeshCount);i++) {
                            var m=materials[i];
                            if (!m || m.renderQueue>2500) continue;
                            int group=VertexToonSlots.Group(m.name,r.sharedMesh.name);
                            if (group<0) continue;
                            buffer.DrawRenderer(r,passes[group],i,0);
                            slots[group]++;
                        }
                    }
                    if (slots[0]+slots[1]+slots[2]==0) throw new InvalidOperationException("No supported toon surfaces");
                    cameraOwner=camera;
                    camera.AddCommandBuffer(CameraEvent.AfterForwardOpaque,buffer);
                } catch { Release(); throw; }
            }
            viewCamera=camera;
            Vector3 light=keyLight ? -keyLight.transform.forward : key;
            var direction=camera.worldToCameraMatrix.MultiplyVector(light.normalized);
            for (int i=0;i<3;i++) {
                passes[i].SetVector("_Key",direction.sqrMagnitude>.01f ? direction : Vector3.forward);
                passes[i].SetFloat("_Power",Mathf.Clamp01(i==0?skin:i==1?hair:fabric));
                passes[i].SetFloat("_Softness",Mathf.Clamp(softness,.4f,2f));
            }
        }

        void LateUpdate() { if (viewCamera) Apply(viewCamera); else Release(); }
        void OnDisable() => Release();

        void Release()
        {
            if (buffer==null) return;
            if (cameraOwner) cameraOwner.RemoveCommandBuffer(CameraEvent.AfterForwardOpaque,buffer);
            buffer.Release();
            buffer=null;
            cameraOwner=null;
            for (int i=0;i<3;i++) {
                slots[i]=0;
                if (!passes[i]) continue;
                if (Application.isPlaying) Destroy(passes[i]);
                else DestroyImmediate(passes[i]);
                passes[i]=null;
            }
        }
    }
}
