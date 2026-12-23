using System;
using System.Collections.Generic;
using UnityEngine;
using UnityEngine.Rendering;
using UniVRM10;

namespace Skylight.VroidRuntime
{
    [DefaultExecutionOrder(12015), DisallowMultipleComponent, RequireComponent(typeof(Vrm10Instance))]
    public sealed class VertexSilkLighting : MonoBehaviour
    {
        public Camera viewCamera;
        public Light keyLight;
        [Range(0,1)] public float gloss=.42f;
        [Range(.008f,.12f)] public float width=.044f;
        [Range(0,1)] public float secondary=.38f;

        const CameraEvent Event=CameraEvent.AfterForwardOpaque;
        readonly List<(SkinnedMeshRenderer mesh,int slot,bool crown)> hair=new();
        Camera attached;
        Transform head;
        Material crown, length;
        CommandBuffer commands;

        static bool Starts(string name,string group) =>
            name.StartsWith("FaceBridge_"+group,StringComparison.Ordinal);

        void Bind()
        {
            var animator=GetComponent<Animator>();
            if (!animator || !animator.isHuman) throw new InvalidOperationException("Expected an Ivory humanoid");
            head=animator.GetBoneTransform(HumanBodyBones.Head);
            bool ivory=false;
            foreach (var r in GetComponentsInChildren<SkinnedMeshRenderer>(true))
            {
                var slots=r.sharedMaterials;
                for (int i=0;i<slots.Length;i++) {
                    if (!slots[i]) continue;
                    var n=slots[i].name;
                    bool bang=Starts(n,"02_Ivory_Fringe");
                    bool top=bang || Starts(n,"03_Cheek_Bunches") || Starts(n,"04_Round_Crown") || Starts(n,"05_Silk_Tips");
                    if (!top && !Starts(n,"18_") && !Starts(n,"19_") && !Starts(n,"20_") && !Starts(n,"22_Front_Plait")) continue;
                    ivory|=bang;
                    var atlas=slots[i].mainTexture;
                    if (!atlas || atlas.width!=(top?900:180) || atlas.height!=768 || i>=r.sharedMesh.subMeshCount)
                        throw new InvalidOperationException("Unexpected hair atlas or submesh");
                    hair.Add((r,i,top));
                }
            }
            if (!head || !ivory || hair.Count!=14) throw new InvalidOperationException("Expected the Ivory hair layout");
            var shader=Resources.Load<Shader>("VertexSilk");
            if (!shader || !shader.isSupported) throw new InvalidOperationException("VertexSilk shader unavailable");
            crown=new Material(shader) { hideFlags=HideFlags.DontSave };
            length=new Material(shader) { hideFlags=HideFlags.DontSave };
            commands=new CommandBuffer { name="Ivory strand highlights" };
        }

        public void Apply(Camera camera,Vector3 toLight)
        {
            try
            {
                if (!camera || !float.IsFinite(toLight.sqrMagnitude) || toLight.sqrMagnitude<.00001f)
                    throw new ArgumentException("A camera and finite light direction are required");
                if (GraphicsSettings.currentRenderPipeline)
                    throw new InvalidOperationException("VertexSilk requires the built-in render pipeline");
                if (commands==null) Bind();
                if (attached!=camera) {
                    if (attached) attached.RemoveCommandBuffer(Event,commands);
                    attached=camera;
                    attached.AddCommandBuffer(Event,commands);
                }
                void Set(Material m,float intensity,float strips)
                {
                    m.SetVector("_Key",toLight.normalized);
                    m.SetVector("_View",-camera.transform.forward);
                    m.SetVector("_HeadUp",head.up);
                    m.SetVector("_Silk",new Vector4(gloss*intensity,width,secondary,strips));
                }
                Set(crown,1,5);
                Set(length,.68f,1);
                commands.Clear();
                if (gloss<=0) return;
                foreach (var part in hair)
                {
                    var r=part.mesh;
                    if (!r || !r.enabled || !r.gameObject.activeInHierarchy || r.forceRenderingOff ||
                        (camera.cullingMask & (1<<r.gameObject.layer))==0) continue;
                    commands.DrawRenderer(r,part.crown?crown:length,part.slot,0);
                }
            }
            catch { Release(); throw; }
        }

        void LateUpdate()
        {
            var camera=viewCamera ? viewCamera : Camera.main;
            var lamp=keyLight ? keyLight : RenderSettings.sun;
            if (!camera || !lamp || !lamp.isActiveAndEnabled || lamp.type!=LightType.Directional) {
                if (commands!=null) Release();
                return;
            }
            try { Apply(camera,-lamp.transform.forward); }
            catch (Exception e) { enabled=false; Debug.LogException(e,this); }
        }

        public void Release()
        {
            if (attached && commands!=null) attached.RemoveCommandBuffer(Event,commands);
            attached=null;
            commands?.Release();
            commands=null;
            hair.Clear();
            if (Application.isPlaying) { Destroy(crown); Destroy(length); }
            else { DestroyImmediate(crown); DestroyImmediate(length); }
            crown=length=null;
        }

        void OnDisable() => Release();
        void OnDestroy() => Release();
    }
}
