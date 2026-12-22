using System;
using UnityEngine;
using UniVRM10;

namespace Skylight.VroidRuntime
{
    [DefaultExecutionOrder(12010), DisallowMultipleComponent, RequireComponent(typeof(Vrm10Instance))]
    public sealed class VertexIrisLighting : MonoBehaviour
    {
        public Camera viewCamera;
        public Light keyLight;
        [Range(0,1)] public float irisLight = .86f;
        [Range(0,1)] public float facets = .86f;
        [Range(0,1)] public float gloss = .95f;
        [Range(0,1)] public float travel = .86f;
        public RenderTexture IrisTexture => atlas;

        SkinnedMeshRenderer mesh;
        Transform head, left, right;
        int index;
        MaterialPropertyBlock saved, block;
        Material pass;
        Texture input;
        RenderTexture atlas;
        Vector4 lastDrift, lastControl;
        Vector2 lastLid;
        int blink, joy, winkL, winkR, laugh, leftClose, rightClose, lidUp, lidDown;
        bool valid;

        void Bind()
        {
            var animator = GetComponent<Animator>();
            if (!animator || !animator.isHuman) throw new InvalidOperationException("Expected an Ivory humanoid");
            head = animator.GetBoneTransform(HumanBodyBones.Head);
            left = animator.GetBoneTransform(HumanBodyBones.LeftEye);
            right = animator.GetBoneTransform(HumanBodyBones.RightEye);
            if (!head || !left || !right) throw new InvalidOperationException("Missing eye rig");
            bool ivory = false;
            SkinnedMeshRenderer owner = null;
            foreach (var r in GetComponentsInChildren<SkinnedMeshRenderer>(true))
            {
                var slots = r.sharedMaterials;
                for (int i=0; i<slots.Length; ++i)
                {
                    var m=slots[i];
                    if (!m) continue;
                    if (m.name.StartsWith("FaceBridge_02_Ivory_Fringe",StringComparison.Ordinal)) ivory=true;
                    if (!m.name.StartsWith("N00_000_00_EyeIris_00_EYE",StringComparison.Ordinal)) continue;
                    if (owner || !m.HasProperty("_ShadeTex") || !m.mainTexture || m.mainTexture.width!=1024 || m.mainTexture.height!=512)
                        throw new InvalidOperationException("Expected a single 1024 x 512 MToon iris");
                    input=m.mainTexture;
                    owner=r;
                    index=i;
                }
            }
            if (!owner || !ivory) throw new InvalidOperationException("Use an Ivory eye build");
            var shader=Resources.Load<Shader>("VertexIris");
            if (!shader || !shader.isSupported) throw new InvalidOperationException("VertexIris shader unavailable");
            saved=new MaterialPropertyBlock();
            block=new MaterialPropertyBlock();
            owner.GetPropertyBlock(saved,index);
            pass=new Material(shader) { hideFlags=HideFlags.DontSave };
            atlas=new RenderTexture(1024,512,0,RenderTextureFormat.ARGB32) {
                name="Vertex Iris", hideFlags=HideFlags.DontSave, wrapMode=TextureWrapMode.Clamp,
                useMipMap=true, autoGenerateMips=true, filterMode=FilterMode.Trilinear
            };
            if (!atlas.Create()) throw new InvalidOperationException("Cannot create iris target");
            var shape=owner.sharedMesh;
            blink=shape.GetBlendShapeIndex("Fcl_EYE_Close");
            joy=shape.GetBlendShapeIndex("Fcl_ALL_Joy");
            winkL=shape.GetBlendShapeIndex("WinkLeft");
            winkR=shape.GetBlendShapeIndex("WinkRight");
            laugh=shape.GetBlendShapeIndex("Laugh");
            leftClose=shape.GetBlendShapeIndex("Fcl_EYE_Close_L");
            rightClose=shape.GetBlendShapeIndex("Fcl_EYE_Close_R");
            lidUp=shape.GetBlendShapeIndex("VertexLidUp");
            lidDown=shape.GetBlendShapeIndex("VertexLidDown");
            mesh=owner;
        }

        float Weight(int i) => i<0 ? 0 : Mathf.Clamp01(mesh.GetBlendShapeWeight(i)*.01f);

        Vector2 Lids()
        {
            if (lidUp<0 || lidDown<0) return Vector2.zero;
            float common=Weight(blink)+.61f*Weight(joy)+.64f*Weight(laugh)+
                .18f*Weight(lidDown)-.11f*Weight(lidUp);
            return new Vector2(common+Weight(rightClose)+Weight(winkR),common+Weight(leftClose)+Weight(winkL));
        }

        Vector2 Offset(Transform eye, Vector3 view, Vector3 light)
        {
            var v=eye.InverseTransformDirection(view);
            var l=eye.InverseTransformDirection(light);
            return new Vector2(
                Mathf.Clamp(-.23f*v.x-.19f*l.x,-.235f,.235f),
                Mathf.Clamp(.055f-.19f*v.y-.126f*l.y,-.102f,.148f)
            )*travel;
        }

        public void Apply(Camera camera, Vector3 toLight)
        {
            if (!camera || toLight.sqrMagnitude<.0001f) throw new ArgumentException("A camera and light direction are required");
            try
            {
                if (!mesh) Bind();
                var view = camera.orthographic ? -camera.transform.forward :
                    (camera.transform.position-(left.position+right.position)*.5f).normalized;
                var light=toLight.normalized;
                var a=Offset(right,view,light);
                var b=Offset(left,view,light);
                var local=head.InverseTransformDirection(light);
                float strength=Mathf.SmoothStep(.54f,1f,Mathf.Clamp01(.5f+.6f*local.z));
                var drift=new Vector4(a.x,a.y,b.x,b.y);
                var control=new Vector4(irisLight*strength,facets,gloss*strength,-local.x);
                var lids=Lids();
                if (!valid || drift!=lastDrift || control!=lastControl || lids!=lastLid || !atlas.IsCreated())
                {
                    pass.SetVector("_Lids",lids);
                    pass.SetVector("_Drift",drift);
                    pass.SetVector("_IrisControl",control);
                    var previous=RenderTexture.active;
                    try { Graphics.Blit(input,atlas,pass); }
                    finally { RenderTexture.active=previous; }
                    lastDrift=drift;
                    lastLid=lids;
                    lastControl=control;
                    valid=true;
                }
                mesh.GetPropertyBlock(block,index);
                block.SetTexture("_MainTex",atlas);
                block.SetTexture("_ShadeTex",atlas);
                mesh.SetPropertyBlock(block,index);
            }
            catch { Release(); throw; }
        }

        void LateUpdate()
        {
            var camera=viewCamera ? viewCamera : Camera.main;
            var light=keyLight ? keyLight : RenderSettings.sun;
            if (!camera || !light || !light.isActiveAndEnabled || light.type!=LightType.Directional)
            {
                if (atlas) Release();
                return;
            }
            try { Apply(camera,-light.transform.forward); }
            catch (Exception e) { enabled=false; Debug.LogException(e,this); }
        }

        public void Release()
        {
            if (mesh && mesh.sharedMaterials.Length>index)
                mesh.SetPropertyBlock(saved.isEmpty ? null : saved,index);
            valid=false;
            mesh=null;
            if (atlas) atlas.Release();
            if (Application.isPlaying) { Destroy(atlas); Destroy(pass); }
            else { DestroyImmediate(atlas); DestroyImmediate(pass); }
            atlas=null;
            pass=null;
        }

        void OnDisable() => Release();
        void OnDestroy() => Release();
    }
}
