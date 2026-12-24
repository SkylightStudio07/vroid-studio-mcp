using System;
using System.Collections.Generic;
using UnityEngine;
using UnityEngine.Rendering;
using UniVRM10;

namespace Skylight.VroidRuntime
{
    [DefaultExecutionOrder(12020), DisallowMultipleComponent, RequireComponent(typeof(Vrm10Instance))]
    public sealed class VertexContourLighting : MonoBehaviour
    {
        public Camera viewCamera;
        public Light keyLight;
        [Range(0,1)] public float cheekPressure=.82f;
        [Range(0,1)] public float backlight=.8f;
        [Range(0,1)] public float distanceCompensation=.78f;
        [Range(0,1)] public float lashInk=.6f;
        public enum FaceMode { MToon, Bare, Silhouette }
        public FaceMode faceMode;
        [Range(0,1)] public float jawPressure=.2f;
        [Range(0,3)] public float cheekWidth=1.05f, chinWidth=.95f, noseWidth, lipWidth;
        public Color cheekColor=new Color32(83,50,57,255), chinColor=new Color32(96,59,57,255);
        public Color noseColor=new Color32(152,85,82,255), lipColor=new Color32(136,68,69,255);
        const CameraEvent EdgeEvent=CameraEvent.AfterForwardOpaque;
        Camera edgeCamera;
        CommandBuffer commands;
        Material edge;

        enum Kind { Skip, Face, Lash, Hair, Ear, Frame, Wire }
        sealed class Slot
        {
            public SkinnedMeshRenderer mesh;
            public int index;
            public Kind kind;
            public float width;
            public Color color;
            public Material source, live;
            public bool outline;
        }
        readonly List<Slot> slots=new();
        Transform head;
        Texture original;
        RenderTexture mask;
        Material pressure;

        static Kind Classify(string name)
        {
            if (name.Contains("_Face_00_SKIN")) return Kind.Face;
            if (name.Contains("_FaceEyeline_00_FACE")) return Kind.Lash;
            if (!name.StartsWith("FaceBridge_",StringComparison.Ordinal)) return Kind.Skip;
            return name.Substring(11).Split('_')[0] switch {
                "01" or "02" or "03" or "04" or "05" or "15" or "16" or "17" => Kind.Hair,
                "07" => Kind.Ear,
                "10" or "11" or "26" or "29" => Kind.Frame,
                "12" or "13" => Kind.Wire,
                _ => Kind.Skip
            };
        }

        void Bind()
        {
            var animator=GetComponent<Animator>();
            if (!animator || !animator.isHuman) throw new InvalidOperationException("Expected a humanoid");
            head=animator.GetBoneTransform(HumanBodyBones.Head);
            bool fringe=false;
            int lashes=0;
            foreach (var mesh in GetComponentsInChildren<SkinnedMeshRenderer>(true)) {
                var materials=mesh.sharedMaterials;
                for(int i=0;i<materials.Length;i++) {
                    var m=materials[i];
                    if (!m) continue;
                    var kind=Classify(m.name);
                    if (kind==Kind.Skip) continue;
                    if (!m.HasProperty("_OutlineWidth") || !m.HasProperty("_OutlineColor"))
                        throw new InvalidOperationException("Expected MToon10");
                    bool bang=m.name.StartsWith("FaceBridge_01_Fringe_Silk",StringComparison.Ordinal);
                    if (kind==Kind.Face || bang) {
                        var map=m.GetTexture("_OutlineWidthTex");
                        if (!map || map.width!=256 || map.height!=256 || !m.IsKeywordEnabled("_MTOON_PARAMETERMAP"))
                            throw new InvalidOperationException("Expected Headset contour maps on face and fringe");
                        if (bang) fringe=true;
                        else original=map;
                    }
                    if (kind==Kind.Lash) lashes++;
                    slots.Add(new Slot { mesh=mesh,index=i,kind=kind,source=m,width=m.GetFloat("_OutlineWidth"),
                        outline=m.GetShaderPassEnabled("FORWARD_BASE_OUTLINE"),
                        color=m.GetColor(kind==Kind.Lash?"_Color":"_OutlineColor") });
                }
            }
            if (!head || !fringe || !original || lashes!=1 || slots.Count!=20)
                throw new InvalidOperationException("Expected the Headset Contour.vrm layout");
            var shader=Resources.Load<Shader>("VertexContour");
            if (!shader || !shader.isSupported) throw new InvalidOperationException("Contour shader unavailable");
            pressure=new Material(shader) {hideFlags=HideFlags.DontSave};
            mask=new RenderTexture(256,256,0,RenderTextureFormat.ARGB32,RenderTextureReadWrite.Linear)
                {wrapMode=TextureWrapMode.Clamp,hideFlags=HideFlags.DontSave};
            if (!mask.Create()) throw new InvalidOperationException("Contour texture unavailable");
            // Keep the cel component's per-slot property blocks intact in either bind order.
            foreach(var s in slots) {
                s.live=new Material(s.source) { name=s.source.name, hideFlags=HideFlags.DontSave };
                var materials=s.mesh.sharedMaterials;
                materials[s.index]=s.live;
                s.mesh.sharedMaterials=materials;
            }
        }

        void Detach()
        {
            if (edgeCamera && commands!=null) edgeCamera.RemoveCommandBuffer(EdgeEvent,commands);
            commands?.Release();
            commands=null;
            edgeCamera=null;
        }

        void DrawEdge(Camera camera,Slot slot,float density)
        {
            if (GraphicsSettings.currentRenderPipeline || camera.rect!=new Rect(0,0,1,1) ||
                camera.stereoEnabled || camera.actualRenderingPath!=RenderingPath.Forward)
                throw new NotSupportedException("Face silhouette requires full-frame built-in forward rendering");
            if (!edge) {
                var shader=Resources.Load<Shader>("VertexFaceEdge");
                if (!shader || !shader.isSupported) throw new InvalidOperationException("Face edge shader unavailable");
                edge=new Material(shader) { hideFlags=HideFlags.DontSave };
            }
            float scale=Mathf.Clamp(Mathf.Sqrt(density*.336f/800),.65f,2.5f);
            edge.SetVector("_EdgeWidths",new Vector4(cheekWidth,chinWidth,noseWidth,lipWidth)*scale);
            edge.SetFloat("_JawPressure",Mathf.Clamp01(jawPressure));
            Color Ink(Color c)=>QualitySettings.activeColorSpace==ColorSpace.Linear?c.linear:c;
            edge.SetVector("_Cheek",Ink(cheekColor));
            edge.SetVector("_Chin",Ink(chinColor));
            edge.SetVector("_NoseEdge",Ink(noseColor));
            edge.SetVector("_Lip",Ink(lipColor));
            if (edgeCamera==camera) return;
            Detach();
            edgeCamera=camera;
            commands=new CommandBuffer { name="Headset face silhouette" };
            int coverage=Shader.PropertyToID("_VertexFaceCoverage");
            commands.GetTemporaryRT(coverage,-1,-1,0,FilterMode.Bilinear,RenderTextureFormat.ARGB32,
                RenderTextureReadWrite.Linear,4);
            commands.SetRenderTarget(coverage);
            commands.ClearRenderTarget(false,true,Color.clear);
            commands.DrawRenderer(slot.mesh,edge,slot.index,0);
            commands.SetRenderTarget(BuiltinRenderTextureType.CameraTarget);
            commands.DrawRenderer(slot.mesh,edge,slot.index,1);
            commands.ReleaseTemporaryRT(coverage);
            camera.AddCommandBuffer(EdgeEvent,commands);
        }

        public void Apply(Camera camera,Vector3 toLight)
        {
            try {
                if (!camera || !float.IsFinite(toLight.sqrMagnitude) || toLight.sqrMagnitude<.00001f)
                    throw new ArgumentException("A camera and finite light direction are required");
                if (!mask) Bind();
                var key=toLight.normalized;
                var forward=camera.transform.forward;
                var delta=head.position-camera.transform.position;
                float depth=Mathf.Max(camera.nearClipPlane,Vector3.Dot(forward,delta));
                float height=camera.orthographic ? 2*camera.orthographicSize :
                    2*depth*Mathf.Tan(.5f*Mathf.Deg2Rad*camera.fieldOfView);
                float pixelsPerMeter=camera.pixelHeight/Mathf.Max(.001f,height);
                float factor=Mathf.Clamp(Mathf.Sqrt(4800/Mathf.Max(1,pixelsPerMeter)),.58f,1.95f);
                float scale=Mathf.Lerp(1,factor,distanceCompensation);
                float rear=backlight*Mathf.SmoothStep(0,1,Mathf.InverseLerp(.04f,.94f,
                    Vector3.Dot(key,camera.orthographic ? forward : delta.normalized)));
                pressure.SetVector("_Pressure",new Vector4(Vector3.Dot(key,head.right),cheekPressure,0,0));
                var active=RenderTexture.active;
                try { Graphics.Blit(original,mask,pressure); }
                finally { RenderTexture.active=active; }
                foreach(var s in slots) {
                    if (s.kind==Kind.Lash) {
                        s.live.SetColor("_Color",s.color*Color.Lerp(Color.white,new Color(.75f,.65f,.74f,1),lashInk));
                    } else {
                        bool face=s.kind==Kind.Face, frame=s.kind==Kind.Frame || s.kind==Kind.Wire;
                        var rim=frame ? new Color(.46f,.51f,.68f) :
                            face ? new Color(.8f,.39f,.33f) : new Color(.92f,.63f,.39f);
                        float weight=rear*(frame?.85f:.86f);
                        float gain=Mathf.Min(scale,s.kind==Kind.Wire?1.07f:frame?1.24f:2);
                        s.live.SetFloat("_OutlineWidth",s.width*gain*(1-.24f*weight));
                        s.live.SetColor("_OutlineColor",Color.Lerp(s.color,rim,weight));
                        if (face) {
                            s.live.SetTexture("_OutlineWidthTex",mask);
                            // The stock grazing rim can leave a white band under the new stroke.
                            s.live.SetColor("_RimColor",faceMode==FaceMode.MToon?s.source.GetColor("_RimColor"):Color.black);
                            s.live.SetFloat("_RimLift",faceMode==FaceMode.MToon?s.source.GetFloat("_RimLift"):0);
                            s.live.SetShaderPassEnabled("FORWARD_BASE_OUTLINE",faceMode==FaceMode.MToon && s.outline);
                            if (faceMode!=FaceMode.MToon) s.live.SetFloat("_OutlineWidth",0);
                            if (faceMode==FaceMode.Silhouette && s.mesh.enabled && s.mesh.gameObject.activeInHierarchy &&
                                (camera.cullingMask & (1<<s.mesh.gameObject.layer))!=0)
                                DrawEdge(camera,s,pixelsPerMeter);
                            else Detach();
                        }
                    }
                }
            }
            catch { Release(); throw; }
        }

        void LateUpdate()
        {
            var cam=viewCamera ? viewCamera : Camera.main;
            var light=keyLight ? keyLight : RenderSettings.sun;
            if (!cam || !light || !light.isActiveAndEnabled || light.type!=LightType.Directional) {
                if (mask) Release();
                return;
            }
            try { Apply(cam,-light.transform.forward); }
            catch (Exception ex) { enabled=false; Debug.LogException(ex,this); }
        }

        public void Release()
        {
            Detach();
            if (edge) {
                if (Application.isPlaying) Destroy(edge);
                else DestroyImmediate(edge);
                edge=null;
            }
            foreach (var s in slots) {
                if (!s.live) continue;
                if (s.mesh) {
                    var materials=s.mesh.sharedMaterials;
                    if (s.index<materials.Length && materials[s.index]==s.live) {
                        materials[s.index]=s.source;
                        s.mesh.sharedMaterials=materials;
                    }
                }
                if (Application.isPlaying) Destroy(s.live);
                else DestroyImmediate(s.live);
            }
            slots.Clear();
            original=null;
            if (mask) mask.Release();
            if (Application.isPlaying) { Destroy(mask); Destroy(pressure); }
            else { DestroyImmediate(mask); DestroyImmediate(pressure); }
            mask=null;
            pressure=null;
        }
        void OnDisable() => Release();
        void OnDestroy() => Release();
    }
}
