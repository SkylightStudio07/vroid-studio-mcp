using System;
using System.Collections.Generic;
using UnityEngine;
using UnityEngine.Rendering;
using UniVRM10;

namespace Skylight.VroidRuntime
{
    [DefaultExecutionOrder(12005), DisallowMultipleComponent, RequireComponent(typeof(Vrm10Instance))]
    public sealed class VertexPortraitLighting : MonoBehaviour
    {
        public Light keyLight;
        [Range(0,1)] public float lidFollow = 1f;
        [Range(0,1)] public float faceShade = .64f;
        [Range(0,1)] public float noseShade = .68f;
        [Range(0,1)] public float chinShade = .82f;
        [Range(0,1)] public float fringeStrength = .72f;
        [Range(.2f,3f)] public float fringeSoftnessMm = 1.15f;
        [Range(0,1)] public float skinLight = .78f;
        [Range(0,1)] public float earTransmission = .82f;
        public RenderTexture FaceTexture => face?.target;
        public RenderTexture NeckTexture => neck?.target;

        sealed class Slot
        {
            public SkinnedMeshRenderer mesh;
            public int index;
            public MaterialPropertyBlock saved = new(), block = new();
            public RenderTexture target;
            public Texture source;

            public void Draw(CommandBuffer cmd, Material pass, Vector4 gains)
            {
                if (!target.IsCreated() && !target.Create()) throw new InvalidOperationException("Lost portrait target");
                pass.SetVector("_Gains",gains);
                cmd.Blit(source,target);
                cmd.SetRenderTarget(target);
                cmd.DrawRenderer(mesh,pass,index,0);
                cmd.GenerateMips(target);
                mesh.GetPropertyBlock(block,index);
                block.SetTexture("_MainTex",target);
                block.SetTexture("_ShadeTex",target);
                if (gains.w<.5f) block.SetColor("_RimColor",Color.black);
                mesh.SetPropertyBlock(block,index);
            }

            public void Restore()
            {
                if (mesh && mesh.sharedMaterials.Length>index) mesh.SetPropertyBlock(saved.isEmpty ? null : saved,index);
                if (!target) return;
                target.Release();
                if (Application.isPlaying) Destroy(target);
                else DestroyImmediate(target);
            }
        }

        Slot face, neck;
        Transform head, left, right;
        Quaternion leftBind, rightBind;
        Material skinPass, neckPass;
        readonly List<(SkinnedMeshRenderer mesh,int index)> casters = new();
        Material projector;
        RenderTexture depth;
        CommandBuffer commands;
        int up, down;
        float initialUp, initialDown;
        int[] closing;
        bool bound;

        static Slot Capture(SkinnedMeshRenderer mesh,int index,Material mat,int size)
        {
            if (!mat.HasProperty("_ShadeTex") || !mat.mainTexture || mat.mainTexture.width!=size || mat.mainTexture.height!=size)
                throw new InvalidOperationException("Unexpected portrait atlas");
            var slot = new Slot { mesh=mesh,index=index,source=mat.mainTexture };
            mesh.GetPropertyBlock(slot.saved,index);
            slot.target=new RenderTexture(size,size,0,RenderTextureFormat.ARGB32) {
                name="Vertex "+mat.name, hideFlags=HideFlags.DontSave, wrapMode=TextureWrapMode.Clamp,
                useMipMap=true, autoGenerateMips=false, filterMode=FilterMode.Trilinear
            };
            return slot;
        }

        void Bind()
        {
            var animator=GetComponent<Animator>();
            if (!animator || !animator.isHuman) throw new InvalidOperationException("Expected a humanoid");
            head=animator.GetBoneTransform(HumanBodyBones.Head);
            left=animator.GetBoneTransform(HumanBodyBones.LeftEye);
            right=animator.GetBoneTransform(HumanBodyBones.RightEye);
            if (!head || !left || !right) throw new InvalidOperationException("Missing eye rig");
            var shader=Resources.Load<Shader>("VertexPortrait");
            if (!shader || !shader.isSupported) throw new InvalidOperationException("VertexPortrait shader unavailable");
            foreach (var r in GetComponentsInChildren<SkinnedMeshRenderer>(true))
            {
                var slots=r.sharedMaterials;
                for (int i=0;i<slots.Length;i++)
                {
                    var m=slots[i];
                    if (!m) continue;
                    if (m.name.StartsWith("FaceBridge_02_Ivory_Fringe",StringComparison.Ordinal) ||
                        m.name.StartsWith("FaceBridge_03_Cheek_Bunches",StringComparison.Ordinal) ||
                        m.name.StartsWith("FaceBridge_05_Silk_Tips",StringComparison.Ordinal) ||
                        m.name.StartsWith("FaceBridge_06_Graphite_Ribbon",StringComparison.Ordinal))
                        casters.Add((r,i));
                    if (m.name.StartsWith("N00_000_00_Face_00_SKIN",StringComparison.Ordinal))
                    {
                        if (face!=null) throw new InvalidOperationException("Multiple faces");
                        face=Capture(r,i,m,1024);
                    }
                    if (m.name.StartsWith("N00_000_00_Body_00_SKIN",StringComparison.Ordinal))
                    {
                        if (neck!=null) throw new InvalidOperationException("Multiple bodies");
                        neck=Capture(r,i,m,2048);
                    }
                }
            }
            if (face==null || neck==null) throw new InvalidOperationException("Missing face or body");
            var mesh=face.mesh.sharedMesh;
            var bones=face.mesh.bones;
            var poses=mesh.bindposes;
            Quaternion Relative(Transform eye)
            {
                int h=Array.IndexOf(bones,head), e=Array.IndexOf(bones,eye);
                if (h<0 || e<0) throw new InvalidOperationException("Missing head or eye bind pose");
                return (poses[h]*poses[e].inverse).rotation;
            }
            leftBind=Relative(left);
            rightBind=Relative(right);
            up=mesh.GetBlendShapeIndex("VertexLidUp");
            down=mesh.GetBlendShapeIndex("VertexLidDown");
            if (up<0 || down<0) throw new InvalidOperationException("Expected an Ivory portrait build");
            initialUp=face.mesh.GetBlendShapeWeight(up);
            initialDown=face.mesh.GetBlendShapeWeight(down);
            closing=Array.ConvertAll(new[] {"Fcl_EYE_Close","Fcl_EYE_Close_L","Fcl_EYE_Close_R",
                "Fcl_ALL_Joy","Fcl_EYE_Joy","Fcl_EYE_Joy_L","Fcl_EYE_Joy_R","Laugh","WinkLeft","WinkRight"},mesh.GetBlendShapeIndex);
            skinPass=new Material(shader) { hideFlags=HideFlags.DontSave };
            neckPass=new Material(shader) { hideFlags=HideFlags.DontSave };
            commands=new CommandBuffer { name="Ivory face lighting" };
            bound=true;
        }

        void ProjectFringe(Vector3 origin,Vector3 light,float scale)
        {
            skinPass.SetFloat("_Fringe",0);
            if (casters.Count==0 || fringeStrength<=0 || light.z<=-.12f) return;
            if (!projector)
            {
                var shader=Resources.Load<Shader>("VertexFringe");
                if (!shader || !shader.isSupported || !SystemInfo.SupportsRenderTextureFormat(RenderTextureFormat.RHalf))
                    throw new InvalidOperationException("Fringe depth projection unavailable");
                projector=new Material(shader) { hideFlags=HideFlags.DontSave };
                depth=new RenderTexture(512,512,0,RenderTextureFormat.RHalf) {
                    name="Ivory fringe depth",hideFlags=HideFlags.DontSave,
                    wrapMode=TextureWrapMode.Clamp,filterMode=FilterMode.Point
                };
            }
            if (!depth.IsCreated() && !depth.Create()) throw new InvalidOperationException("Lost fringe target");
            // Limit grazing angles to keep the cast close to the bangs.
            var z=head.TransformDirection(new Vector3(light.x*.62f,light.y*.66f,Mathf.Max(.5f,light.z)).normalized);
            var x=Vector3.Cross(head.up,z).normalized;
            var y=Vector3.Cross(z,x);
            void Axes(Material pass)
            {
                pass.SetVector("_Origin",origin);
                pass.SetVector("_AxisX",x*(scale/340f));
                pass.SetVector("_AxisY",y*(scale/340f));
                pass.SetVector("_AxisZ",z*(scale/480f));
            }
            Axes(projector);
            Axes(skinPass);
            commands.SetRenderTarget(depth);
            commands.ClearRenderTarget(false,true,Color.clear);
            foreach (var caster in casters)
                if (caster.mesh && caster.mesh.enabled && caster.mesh.gameObject.activeInHierarchy && !caster.mesh.forceRenderingOff)
                    commands.DrawRenderer(caster.mesh,projector,caster.index,0);
            skinPass.SetTexture("_HairDepth",depth);
            skinPass.SetFloat("_Fringe",fringeStrength*Mathf.SmoothStep(0,1,Mathf.InverseLerp(-.12f,.4f,light.z)));
            skinPass.SetFloat("_Penumbra",fringeSoftnessMm/340f);
        }

        public void Apply(Vector3 toLight)
        {
            if (!float.IsFinite(toLight.sqrMagnitude) || toLight.sqrMagnitude<.00001f)
                throw new ArgumentException("A finite light direction is required");
            try
            {
                if (!bound) Bind();
                var origin=(left.position+right.position)*.5f;
                var scale=1000f/Mathf.Max(.001f,Mathf.Abs(head.lossyScale.y));
                var light=head.InverseTransformDirection(toLight.normalized);
                float closure=0;
                foreach (int i in closing)
                    if (i>=0) closure=Mathf.Max(closure,face.mesh.GetBlendShapeWeight(i)*.01f);
                float Vertical(Transform eye,Quaternion rest) =>
                    (Quaternion.Inverse(rest)*head.InverseTransformDirection(eye.forward)).y;
                float vertical=.5f*(Vertical(left,leftBind)+Vertical(right,rightBind));
                float pitch=Mathf.Clamp(vertical/.173648f,-1,1)*lidFollow*(1-Mathf.Clamp01(closure));
                face.mesh.SetBlendShapeWeight(up,100*Mathf.Max(0,pitch));
                face.mesh.SetBlendShapeWeight(down,100*Mathf.Max(0,-pitch));
                void SetAxes(Material pass)
                {
                    pass.SetVector("_Origin",origin);
                    pass.SetVector("_Right",head.right*scale);
                    pass.SetVector("_Up",head.up*scale);
                    pass.SetVector("_Forward",head.forward*scale);
                    pass.SetVector("_Key",light);
                }
                SetAxes(skinPass);
                SetAxes(neckPass);
                skinPass.SetVector("_Skin",new Vector4(skinLight,earTransmission,0,0));
                commands.Clear();
                ProjectFringe(origin,light,scale);
                face.Draw(commands,skinPass,new Vector4(faceShade,noseShade,0,0));
                neck.Draw(commands,neckPass,new Vector4(0,0,chinShade,1));
                var previous=RenderTexture.active;
                try { Graphics.ExecuteCommandBuffer(commands); }
                finally { RenderTexture.active=previous; }
            }
            catch { Release(); throw; }
        }

        void LateUpdate()
        {
            var lamp=keyLight ? keyLight : RenderSettings.sun;
            if (!lamp || !lamp.isActiveAndEnabled || lamp.type!=LightType.Directional) { if (bound) Release(); return; }
            try { Apply(-lamp.transform.forward); }
            catch (Exception e) { enabled=false; Debug.LogException(e,this); }
        }

        public void Release()
        {
            if (bound && face.mesh) {
                face.mesh.SetBlendShapeWeight(up,initialUp);
                face.mesh.SetBlendShapeWeight(down,initialDown);
            }
            bound=false;
            face?.Restore();
            neck?.Restore();
            face=neck=null;
            commands?.Release();
            commands=null;
            casters.Clear();
            if (depth) depth.Release();
            if (Application.isPlaying) { Destroy(depth); Destroy(projector); }
            else { DestroyImmediate(depth); DestroyImmediate(projector); }
            depth=null;
            projector=null;
            if (Application.isPlaying) { Destroy(skinPass); Destroy(neckPass); }
            else { DestroyImmediate(skinPass); DestroyImmediate(neckPass); }
            skinPass=neckPass=null;
        }

        void OnDisable() => Release();
        void OnDestroy() => Release();
    }
}
