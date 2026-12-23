using System;
using UnityEngine;
using UniVRM10;

namespace Skylight.VroidRuntime
{
    [DefaultExecutionOrder(12030), DisallowMultipleComponent, RequireComponent(typeof(Vrm10Instance))]
    public sealed class VertexViewFit : MonoBehaviour
    {
        public Camera viewCamera;
        [Range(0,1)] public float strength=1;
        [Range(0,1)] public float orbit=1;
        [Range(0,1)] public float profile=1;
        [Range(0,1)] public float pitch=1;
        static readonly string[] Keys={"OrbitPlus","OrbitMinus","TurnPlus","TurnMinus","Profile","High","Low"};
        readonly int[] indices=new int[Keys.Length];
        readonly float[] saved=new float[Keys.Length];
        SkinnedMeshRenderer face;
        Mesh bound;
        Transform head, left, right;
        int blink, winkL, winkR;
        readonly int[] closedSmiles=new int[3];

        static float Ramp(float a,float b,float angle) =>
            Mathf.SmoothStep(0,1,Mathf.InverseLerp(a,b,angle));

        void Bind()
        {
            var animator=GetComponent<Animator>();
            if (!animator || !animator.isHuman) throw new InvalidOperationException("Expected a humanoid");
            head=animator.GetBoneTransform(HumanBodyBones.Head);
            left=animator.GetBoneTransform(HumanBodyBones.LeftEye);
            right=animator.GetBoneTransform(HumanBodyBones.RightEye);
            if (!head || !left || !right) throw new InvalidOperationException("Head and eyes required");
            foreach (var r in GetComponentsInChildren<SkinnedMeshRenderer>(true)) {
                var mesh=r.sharedMesh;
                if (!mesh || mesh.GetBlendShapeIndex("VertexViewOrbitPlus")<0) continue;
                int Find(string name) {
                    int index=mesh.GetBlendShapeIndex(name);
                    if(index<0) throw new InvalidOperationException("Missing shape "+name);
                    return index;
                }
                for (int i=0;i<Keys.Length;i++) {
                    indices[i]=Find("VertexView"+Keys[i]);
                    saved[i]=r.GetBlendShapeWeight(indices[i]);
                }
                blink=Find("Fcl_EYE_Close");
                winkL=Find("Fcl_EYE_Close_L");
                winkR=Find("Fcl_EYE_Close_R");
                closedSmiles[0]=mesh.GetBlendShapeIndex("SignatureClosed");
                closedSmiles[1]=mesh.GetBlendShapeIndex("SmirkClosed");
                closedSmiles[2]=mesh.GetBlendShapeIndex("TalkWarmClosed");
                face=r;
                bound=mesh;
                return;
            }
            throw new InvalidOperationException("Expected the Headset View.vrm keys");
        }

        public void Apply(Camera camera)
        {
            try {
                if (!camera) throw new ArgumentNullException(nameof(camera));
                if (!face || face.sharedMesh!=bound) { Release(); Bind(); }
                var eye=(left.position+right.position)*.5f;
                var toCamera=camera.orthographic ? -camera.transform.forward : camera.transform.position-eye;
                if (!float.IsFinite(toCamera.sqrMagnitude) || toCamera.sqrMagnitude<1e-8f)
                    throw new ArgumentException("Invalid view direction");
                var v=head.InverseTransformDirection(toCamera.normalized);
                float yaw=Mathf.Atan2(v.x,v.z)*Mathf.Rad2Deg;
                float tilt=Mathf.Asin(Mathf.Clamp(v.y,-1,1))*Mathf.Rad2Deg;
                float a=Mathf.Abs(yaw);
                float power=100*Mathf.Clamp01(strength)*(1-Ramp(92,120,a))*(1-Ramp(48,75,Mathf.Abs(tilt)));
                float vertical=Ramp(4,28,Mathf.Abs(tilt))*Mathf.Clamp01(pitch);
                float side=Ramp(37,78,a);
                float turn=power*Ramp(4,32,a)*(1-side)*(1-vertical);
                float both=face.GetBlendShapeWeight(blink);
                foreach(int index in closedSmiles)
                    if(index>=0) both+=face.GetBlendShapeWeight(index);
                float close=Mathf.Max(both,Mathf.Max(face.GetBlendShapeWeight(winkL),
                    face.GetBlendShapeWeight(winkR)));
                float socket=turn*Mathf.Clamp01(orbit)*(1-Ramp(15,95,close));
                // UniVRM mirrors X. A camera on local +X sees the source +X orbit on the far side.
                void Set(int i,float value) {
                    if (face.GetBlendShapeWeight(indices[i])!=value)
                        face.SetBlendShapeWeight(indices[i],value);
                }
                Set(0,yaw>0?socket:0);
                Set(1,yaw<0?socket:0);
                Set(2,yaw>0?turn:0);
                Set(3,yaw<0?turn:0);
                Set(4,power*side*(1-vertical)*Mathf.Clamp01(profile));
                Set(5,tilt>0?power*vertical:0);
                Set(6,tilt<0?power*vertical:0);
            }
            catch { Release(); throw; }
        }

        void LateUpdate()
        {
            var camera=viewCamera ? viewCamera : Camera.main;
            if (!camera) { Release(); return; }
            try { Apply(camera); }
            catch (Exception e) { enabled=false; Debug.LogException(e,this); }
        }

        public void Release()
        {
            if (face && bound && face.sharedMesh==bound)
                for (int i=0;i<Keys.Length;i++) face.SetBlendShapeWeight(indices[i],saved[i]);
            face=null;
            bound=null;
        }

        void OnDisable() => Release();
        void OnDestroy() => Release();
    }
}
