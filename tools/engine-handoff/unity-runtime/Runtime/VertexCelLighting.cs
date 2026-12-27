using System;
using System.Collections.Generic;
using UnityEngine;
using UnityEngine.Rendering;
using UniVRM10;

namespace Skylight.VroidRuntime
{
    [DefaultExecutionOrder(12000), DisallowMultipleComponent, RequireComponent(typeof(Vrm10Instance))]
    public sealed class VertexCelLighting : MonoBehaviour
    {
        public Light keyLight;
        public Camera viewCamera;
        [Range(0, 1)] public float noseStrength;
        [Range(0, 1)] public float fringeStrength = .74f;
        [Range(0, .5f)] public float faceShade = .12f;
        [Range(0, 1)] public float rimStrength = .52f;
        [Range(0, 1)] public float sdfStrength;
        [Range(.005f, .08f)] public float sdfSoftness = .021f;
        public bool headsetLids;
        [Range(0,1)] public float lidShadow = .95f, scleraTint = .95f, lashInk = .90f, lidFold = .95f, innerTip = .90f;
        public RenderTexture FaceTexture => skin;

        sealed class Slot
        {
            public SkinnedMeshRenderer mesh;
            public int index;
            public MaterialPropertyBlock saved, current;
            public Texture source;
            public Vector4 state, settings;
            public bool painted;
        }

        readonly List<Slot> hair = new();
        Slot face;
        Slot sclera, lashes;
        RenderTexture whiteMap, lineMap;
        int blink, winkL, winkR, closeL, closeR, signature, smirk, talk;
        MaterialPropertyBlock sdfBlock;
        Color shade, lit;
        Transform head, leftEye, rightEye;
        Material projector;
        Texture main;
        RenderTexture depth, skin;
        CommandBuffer commands;

        static Slot Capture(SkinnedMeshRenderer mesh, int i)
        {
            var slot = new Slot { mesh = mesh, index = i, saved = new(), current = new() };
            mesh.GetPropertyBlock(slot.saved, i);
            mesh.GetPropertyBlock(slot.current, i);
            return slot;
        }

        void BindLids()
        {
            var mesh=face.mesh;
            var shape=mesh.sharedMesh;
            var materials=mesh.sharedMaterials;
            int white=-1, ink=-1;
            for(int i=0;i<materials.Length;i++) {
                var m=materials[i];
                if (!m) continue;
                if (m.name.StartsWith("N00_000_00_EyeWhite_00_EYE",StringComparison.Ordinal)) white=i;
                if (m.name.StartsWith("N00_000_00_FaceEyeline_00_FACE",StringComparison.Ordinal)) ink=i;
            }
            bool Valid(int index,int width) => index>=0 && materials[index].HasProperty("_ShadeTex") &&
                materials[index].mainTexture && materials[index].mainTexture.width==width &&
                materials[index].mainTexture.height==512;
            blink=shape.GetBlendShapeIndex("Fcl_EYE_Close");
            closeR=shape.GetBlendShapeIndex("Fcl_EYE_Close_R");
            closeL=shape.GetBlendShapeIndex("Fcl_EYE_Close_L");
            winkR=shape.GetBlendShapeIndex("WinkRight");
            winkL=shape.GetBlendShapeIndex("WinkLeft");
            signature=shape.GetBlendShapeIndex("SignatureClosed");
            smirk=shape.GetBlendShapeIndex("SmirkClosed");
            talk=shape.GetBlendShapeIndex("TalkWarmClosed");
            if (!Valid(white,1024) || !Valid(ink,2048) || sdfBlock==null || blink<0 ||
                signature<0 || smirk<0 || talk<0 || shape.GetBlendShapeIndex("VertexViewHigh")<0)
                throw new InvalidOperationException("Expected the Headset portrait and its paired eye maps");
            sclera=Capture(mesh,white);
            lashes=Capture(mesh,ink);
            projector.SetFloat("_Ink36",materials[ink].name.Contains("_HeadsetInk36") ? 1 : 0);
            sclera.source=materials[white].mainTexture;
            lashes.source=materials[ink].mainTexture;
            whiteMap=Target(1024,RenderTextureFormat.ARGB32,"Vertex sclera",512);
            lineMap=Target(2048,RenderTextureFormat.ARGB32,"Vertex lashes",512);
        }

        void ProjectLids(Vector3 light)
        {
            projector.SetFloat("_LidOn",0);
            if (!headsetLids) {
                if (sclera!=null) ReleaseLids();
                return;
            }
            if (sclera==null) BindLids();
            float Weight(int i) => i<0 ? 0 : Mathf.Clamp01(face.mesh.GetBlendShapeWeight(i)*.01f);
            float common=Weight(blink)+Weight(signature)+Weight(smirk)+Weight(talk);
            float r=Mathf.Clamp01(common+Weight(closeR)+Weight(winkR));
            float l=Mathf.Clamp01(common+Weight(closeL)+Weight(winkL));
            if (Mathf.Min(l,r)>=.985f) {
                Restore(sclera);
                Restore(lashes);
                return;
            }
            projector.SetFloat("_LidOn",1);
            var state=new Vector4(r,l,-light.x,light.y);
            projector.SetVector("_LidState",state);
            projector.SetVector("_LidWeight",new Vector4(lidShadow,scleraTint,lashInk,lidFold));
            projector.SetFloat("_LidTip",innerTip);
            projector.SetTexture("_WhiteSource",sclera.source);
            projector.SetTexture("_LineSource",lashes.source);
            ProjectSlot(sclera,whiteMap,4,state,new Vector4(lidShadow,scleraTint,0,0));
            ProjectSlot(lashes,lineMap,5,new Vector4(r,l,0,0),new Vector4(lashInk,lidFold,0,0));
        }

        void ProjectSlot(Slot slot,RenderTexture map,int pass,Vector4 state,Vector4 settings)
        {
            if (!slot.painted || state!=slot.state || settings!=slot.settings || !map.IsCreated()) {
                commands.Blit(slot.source,map,projector,pass);
                slot.painted=true;
                slot.state=state;
                slot.settings=settings;
            }
            slot.current.SetTexture("_MainTex",map);
            slot.current.SetTexture("_ShadeTex",map);
            slot.mesh.SetPropertyBlock(slot.current,slot.index);
        }

        void ReleaseLids()
        {
            Restore(sclera);
            Restore(lashes);
            sclera=lashes=null;
            DisposeObject(whiteMap);
            DisposeObject(lineMap);
            whiteMap=lineMap=null;
        }

        static bool IsFringe(string n) =>
            n.StartsWith("FaceBridge_02_Rose_Fringe", StringComparison.Ordinal) ||
            n.StartsWith("FaceBridge_03_Left_Curtain", StringComparison.Ordinal) ||
            n.StartsWith("FaceBridge_04_Right_Tuck", StringComparison.Ordinal) ||
            n.StartsWith("FaceBridge_06_Veil_Tips", StringComparison.Ordinal) ||
            n.StartsWith("FaceBridge_01_Fringe_Silk", StringComparison.Ordinal) ||
            n.StartsWith("FaceBridge_02_Hairline_Details", StringComparison.Ordinal) ||
            n.StartsWith("FaceBridge_03_Temple_Curls", StringComparison.Ordinal) ||
            n.StartsWith("FaceBridge_04_Locks_Over_Cups", StringComparison.Ordinal);

        static RenderTexture Target(int side, RenderTextureFormat format, string label, int height=0)
        {
            var rt = new RenderTexture(side, height==0 ? side : height, 0, format) {
                name = label, wrapMode = TextureWrapMode.Clamp, hideFlags = HideFlags.DontSave,
                useMipMap=height>0, autoGenerateMips=height>0
            };
            if (!rt.Create()) {
                DisposeObject(rt);
                throw new InvalidOperationException("Failed to allocate " + label);
            }
            return rt;
        }

        void Bind()
        {
            var animator = GetComponent<Animator>();
            if (!animator || !animator.isHuman) throw new InvalidOperationException("Humanoid rig required");
            head = animator.GetBoneTransform(HumanBodyBones.Head);
            leftEye = animator.GetBoneTransform(HumanBodyBones.LeftEye);
            rightEye = animator.GetBoneTransform(HumanBodyBones.RightEye);
            if (!head || !leftEye || !rightEye) throw new InvalidOperationException("Missing head or eyes");
            var shader = Resources.Load<Shader>("VertexFringe");
            if (!shader || !shader.isSupported) throw new InvalidOperationException("VertexFringe shader unavailable");

            foreach (var mesh in GetComponentsInChildren<SkinnedMeshRenderer>(true))
            {
                var materials = mesh.sharedMaterials;
                for (int i = 0; i < materials.Length; i++)
                {
                    var m = materials[i];
                    if (!m) continue;
                    if (IsFringe(m.name)) hair.Add(Capture(mesh, i));
                    if (!m.name.StartsWith("N00_000_00_Face_00_SKIN", StringComparison.Ordinal)) continue;
                    if (face != null || !m.HasProperty("_ShadeTex") || !m.mainTexture || m.mainTexture.width != 1024 || m.mainTexture.height != 1024)
                        throw new InvalidOperationException("Expected one 1024px Vertex MToon face");
                    face = Capture(mesh, i);
                    main = m.mainTexture;
                    if (mesh.sharedMesh && mesh.sharedMesh.GetBlendShapeIndex("SignatureClosed") >= 0 &&
                        m.HasProperty("_ShadeColor") && m.HasProperty("_Color")) {
                        sdfBlock = new MaterialPropertyBlock();
                        mesh.GetPropertyBlock(sdfBlock, i);
                        shade = sdfBlock.HasColor("_ShadeColor") ? sdfBlock.GetColor("_ShadeColor") : m.GetColor("_ShadeColor");
                        lit = sdfBlock.HasColor("_Color") ? sdfBlock.GetColor("_Color") : m.GetColor("_Color");
                    }
                }
            }
            if (face == null || hair.Count != 4) throw new InvalidOperationException("Expected Rose or Headset UnityBase");
            projector = new Material(shader) { hideFlags = HideFlags.DontSave };
            depth = Target(512, RenderTextureFormat.RHalf, "Vertex fringe projection");
            skin = Target(1024, RenderTextureFormat.ARGB32, "Vertex face composite");
            commands = new CommandBuffer { name = "Vertex cel lighting" };
        }

        void LateUpdate()
        {
            var lightSource = keyLight ? keyLight : RenderSettings.sun;
            try
            {
                if (lightSource && lightSource.isActiveAndEnabled && lightSource.type == LightType.Directional)
                    Apply(-lightSource.transform.forward,viewCamera ? viewCamera : Camera.main);
                else if (commands != null) Release();
            }
            catch (Exception e)
            {
                Release();
                enabled = false;
                Debug.LogException(e, this);
            }
        }

        public void Apply(Vector3 toLight) => Apply(toLight,viewCamera);

        public void Apply(Vector3 toLight, Camera camera)
        {
            if (!float.IsFinite(toLight.sqrMagnitude) || toLight.sqrMagnitude < .00001f)
                throw new ArgumentException("A finite light direction is required");
            if (commands == null)
            {
                try { Bind(); }
                catch { Release(); throw; }
            }
            var origin = (leftEye.position + rightEye.position) * .5f;
            var up = head.up;
            // Calibrate the light map in world space around the eye midpoint.
            var right = (rightEye.position - leftEye.position).normalized;
            var vertical = Vector3.ProjectOnPlane(up, right).normalized;
            if (vertical.sqrMagnitude < .1f) vertical = transform.up;
            var z = toLight.normalized;
            var x = Vector3.Cross(Mathf.Abs(Vector3.Dot(z, vertical)) > .96f ? right : vertical, z).normalized;
            var y = Vector3.Cross(z, x);
            float scale = Mathf.Max(.0001f, Mathf.Abs(transform.lossyScale.y));
            projector.SetVector("_Origin", origin);
            projector.SetVector("_AxisX", x / (.48f * scale));
            projector.SetVector("_AxisY", y / (.48f * scale));
            projector.SetVector("_AxisZ", z / (.48f * scale));
            projector.SetVector("_HeadUp", vertical / scale);
            projector.SetVector("_HeadRight", new Vector4(right.x/scale, right.y/scale, right.z/scale, -Vector3.Dot(right, z)));
            float sdf = sdfBlock == null ? 0 : Mathf.Clamp01(sdfStrength);
            projector.SetFloat("_Density", fringeStrength * (1 - .57f * sdf));
            projector.SetFloat("_FaceShade", faceShade * (1 - sdf));
            projector.SetTexture("_HairDepth", depth);
            commands.Clear();
            commands.SetRenderTarget(depth);
            commands.ClearRenderTarget(false, true, Color.clear);
            foreach (var h in hair)
            {
                if (h.mesh.enabled && h.mesh.gameObject.activeInHierarchy)
                    commands.DrawRenderer(h.mesh, projector, h.index, 0);
                h.current.SetColor("_RimColor", new Color(.10f, .064f, .052f) * rimStrength);
                h.current.SetFloat("_RimFresnelPower", 4.2f);
                h.current.SetFloat("_RimLift", .025f);
                h.current.SetFloat("_RimLightingMix", .65f);
                h.mesh.SetPropertyBlock(h.current, h.index);
            }
            var block = face.current;
            projector.SetFloat("_SdfStrength", sdf);
            var local = head.InverseTransformDirection(z);
            try { ProjectLids(local); }
            catch { ReleaseLids(); throw; }
            if (sdf > 0 || headsetLids) {
                projector.SetVector("_SdfKey", new Vector4(-local.x, local.y, local.z, Mathf.Clamp(sdfSoftness,.005f,.08f)));
                projector.SetTexture("_SkinSource", main);
                commands.Blit(main, skin, projector, 3);
                block = sdfBlock;
                var white = new Color(1, 1, 1, lit.a);
                block.SetColor("_Color", Color.Lerp(lit, white, sdf));
                block.SetColor("_ShadeColor", Color.Lerp(shade, white, sdf));
            } else commands.Blit(main, skin);
            commands.SetRenderTarget(skin);
            commands.DrawRenderer(face.mesh, projector, face.index, 1);
            if (camera && noseStrength>0) {
                var ray=camera.orthographic ? -camera.transform.forward : camera.transform.position-origin;
                var view=head.InverseTransformDirection(ray.normalized);
                var light=head.InverseTransformDirection(z);
                float visible=Mathf.SmoothStep(0,1,Mathf.InverseLerp(.16f,.60f,view.z));
                if (visible>0) {
                    projector.SetTexture("_SkinSource",main);
                    projector.SetVector("_Nose",new Vector4(view.x,light.x,light.y,visible*Mathf.Clamp01(noseStrength)));
                    commands.DrawRenderer(face.mesh,projector,face.index,2);
                }
            }
            var previous = RenderTexture.active;
            try { Graphics.ExecuteCommandBuffer(commands); }
            finally { RenderTexture.active = previous; }
            block.SetTexture("_MainTex", skin);
            block.SetTexture("_ShadeTex", skin);
            face.mesh.SetPropertyBlock(block, face.index);
        }

        static void DisposeObject(UnityEngine.Object o)
        {
            if (!o) return;
            if (Application.isPlaying) Destroy(o);
            else DestroyImmediate(o);
        }

        static void Restore(Slot slot)
        {
            if (slot != null && slot.mesh && slot.mesh.sharedMaterials.Length > slot.index)
                slot.mesh.SetPropertyBlock(slot.saved.isEmpty ? null : slot.saved, slot.index);
        }

        public void Release()
        {
            ReleaseLids();
            Restore(face);
            foreach (var h in hair) Restore(h);
            hair.Clear();
            commands?.Release();
            commands = null;
            DisposeObject(skin);
            DisposeObject(depth);
            DisposeObject(projector);
            skin = depth = null;
            projector = null;
            main = null;
            face = null;
            sdfBlock = null;
        }

        void OnDisable() => Release();
        void OnDestroy() => Release();
    }
}
