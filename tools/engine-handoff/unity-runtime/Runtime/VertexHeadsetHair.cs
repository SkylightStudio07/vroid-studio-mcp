using System;
using System.Collections.Generic;
using UnityEngine;
using UnityEngine.Rendering;
using UniVRM10;

namespace Skylight.VroidRuntime
{
    [DefaultExecutionOrder(12016), DisallowMultipleComponent, RequireComponent(typeof(Vrm10Instance))]
    public sealed class VertexHeadsetHair : MonoBehaviour
    {
        public Camera viewCamera;
        public Light keyLight;
        [Range(0,1)] public float strength=.95f;
        [Range(.001f,.0105f)] public float halfWidth=.0049f;
        [Range(0,1)] public float shine=.94f;
        [Range(0,1)] public float plumeStrength;
        [Range(0,1)] public float plumeShadow=.88f;

        const CameraEvent Event=CameraEvent.AfterForwardOpaque;
        readonly List<(SkinnedMeshRenderer mesh,int index,int kind)> slots=new();
        readonly Material[] layers=new Material[3];
        Camera attached;
        Transform head, left, right;
        CommandBuffer commands;

        static int Kind(string name)
        {
            if (!name.StartsWith("FaceBridge_",StringComparison.Ordinal)) return -1;
            var part=name.Substring(11);
            if (part.StartsWith("01_Fringe_Silk") || part.StartsWith("02_Hairline_Details") ||
                part.StartsWith("03_Temple_Curls") || part.StartsWith("04_Locks_Over_Cups")) return 0;
            if (part.StartsWith("05_Wrapped_Crown")) return 1;
            if (part.StartsWith("15_Windfall_") || part.StartsWith("16_Undercurl_") ||
                part.StartsWith("17_Breeze_")) return 2;
            return -1;
        }

        void Bind()
        {
            var animator=GetComponent<Animator>();
            if (!animator || !animator.isHuman) throw new InvalidOperationException("Humanoid required");
            head=animator.GetBoneTransform(HumanBodyBones.Head);
            left=animator.GetBoneTransform(HumanBodyBones.LeftEye);
            right=animator.GetBoneTransform(HumanBodyBones.RightEye);
            var shader=Resources.Load<Shader>("VertexHeadsetHair");
            if (!shader || !shader.isSupported) throw new InvalidOperationException("Headset hair shader unavailable");
            var counts=new int[3];
            foreach (var mesh in GetComponentsInChildren<SkinnedMeshRenderer>(true)) {
                var materials=mesh.sharedMaterials;
                for (int i=0;i<materials.Length;i++) {
                    if (!materials[i]) continue;
                    int k=Kind(materials[i].name);
                    if (k<0) continue;
                    var atlas=materials[i].mainTexture;
                    if (!atlas || atlas.width!=(k==0?750:150) || atlas.height!=640 ||
                        !mesh.sharedMesh || i>=mesh.sharedMesh.subMeshCount)
                        throw new InvalidOperationException("Unexpected Headset hair atlas");
                    if (!layers[k]) {
                        layers[k]=new Material(shader) { hideFlags=HideFlags.DontSave };
                        layers[k].SetTexture("_Pigment",atlas);
                    } else if (layers[k].GetTexture("_Pigment")!=atlas)
                        throw new InvalidOperationException("Expected shared hair atlas");
                    slots.Add((mesh,i,k));
                    counts[k]++;
                }
            }
            if (!head || !left || !right || counts[0]!=4 || counts[1]!=1 || counts[2]!=6)
                throw new InvalidOperationException("Expected the Headset hair layout");
            commands=new CommandBuffer { name="Headset hair pigment" };
        }

        public void Apply(Camera camera,Vector3 toLight)
        {
            try {
                if (!camera || !float.IsFinite(toLight.sqrMagnitude) || toLight.sqrMagnitude<.00001f)
                    throw new ArgumentException("Camera and finite light direction required");
                if (GraphicsSettings.currentRenderPipeline || camera.actualRenderingPath!=RenderingPath.Forward)
                    throw new InvalidOperationException("Headset hair requires built-in Forward");
                if (strength<=0) { Detach(); return; }
                if (commands==null) Bind();
                if (attached!=camera) {
                    Detach();
                    attached=camera;
                    attached.AddCommandBuffer(Event,commands);
                }
                var center=(left.position+right.position)*.5f;
                var local=head.localToWorldMatrix;
                local.SetColumn(3,new Vector4(center.x,center.y,center.z,1));
                var frame=Matrix4x4.Scale(new Vector3(-1,1,1))*local.inverse;
                var view=camera.orthographic ? -camera.transform.forward : camera.transform.position-center;
                for (int i=0;i<layers.Length;i++) {
                    var layer=layers[i];
                    layer.SetMatrix("_WorldToHair",frame);
                    layer.SetVector("_HairKey",frame.MultiplyVector(toLight).normalized);
                    layer.SetVector("_HairView",frame.MultiplyVector(view).normalized);
                    layer.SetVector("_Plume",new Vector4(Mathf.Clamp01(plumeStrength),Mathf.Clamp01(plumeShadow),0,0));
                    layer.SetVector("_Hair",new Vector4(i,Mathf.Clamp(halfWidth,.001f,.0105f),
                        Mathf.Clamp01(shine),Mathf.Clamp01(strength)));
                }
                commands.Clear();
                foreach (var (mesh,index,kind) in slots) {
                    if (!mesh || !mesh.enabled || !mesh.gameObject.activeInHierarchy || mesh.forceRenderingOff ||
                        (camera.cullingMask & (1<<mesh.gameObject.layer))==0) continue;
                    commands.DrawRenderer(mesh,layers[kind],index,0);
                }
            }
            catch { Release(); throw; }
        }

        void Detach()
        {
            if (attached && commands!=null) attached.RemoveCommandBuffer(Event,commands);
            attached=null;
        }

        public void Release()
        {
            Detach();
            commands?.Release();
            commands=null;
            slots.Clear();
            for (int i=0;i<layers.Length;i++) {
                if (!layers[i]) continue;
                if (Application.isPlaying) Destroy(layers[i]);
                else DestroyImmediate(layers[i]);
                layers[i]=null;
            }
        }

        void LateUpdate()
        {
            var camera=viewCamera ? viewCamera : Camera.main;
            var light=keyLight ? keyLight : RenderSettings.sun;
            if (!camera || !light || !light.isActiveAndEnabled || light.type!=LightType.Directional) {
                Detach();
                return;
            }
            try { Apply(camera,-light.transform.forward); }
            catch (Exception e) { enabled=false; Debug.LogException(e,this); }
        }

        void OnDisable() => Release();
        void OnDestroy() => Release();
    }
}
