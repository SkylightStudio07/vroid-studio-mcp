using System;
using UnityEngine;

namespace Skylight.VroidRuntime
{
    [DefaultExecutionOrder(11900), DisallowMultipleComponent, RequireComponent(typeof(Animator))]
    public sealed class VertexExpressionMotion : MonoBehaviour
    {
        public enum Reaction { Signature, Smirk, TalkWarm }

        [Serializable]
        public sealed class Clip
        {
            public string expression;
            public float duration;
            public float[] gaze, yaw, pitch, roll, strength, blink, speech, marks;

            static float Curve(float[] points, float t)
            {
                for (int i=2; i<points.Length; i+=2)
                {
                    if (t>points[i]) continue;
                    float x=Mathf.InverseLerp(points[i-2],points[i],t);
                    return Mathf.Lerp(points[i-1],points[i+1],x*x*x*(10+x*(-15+6*x)));
                }
                return points[points.Length-1];
            }

            public Frame Sample(float time)
            {
                if (!float.IsFinite(time)) throw new ArgumentOutOfRangeException(nameof(time));
                float t=Mathf.Clamp(time,0,duration);
                return new Frame {
                    gaze=Curve(gaze,t), yaw=Curve(yaw,t), pitch=Curve(pitch,t), roll=Curve(roll,t),
                    strength=Curve(strength,t), blink=Curve(blink,t), speech=Curve(speech,t)
                };
            }
        }

        [Serializable] public struct Frame
        {
            public float gaze, yaw, pitch, roll, strength, blink, speech;
        }
        [Serializable] sealed class Library { public Clip[] clips; }
        static Library data;
        public static Clip GetClip(Reaction id)
        {
            if (data==null)
            {
                var json=Resources.Load<TextAsset>("HeadsetReactions");
                if (!json) throw new InvalidOperationException("Missing HeadsetReactions.json");
                data=JsonUtility.FromJson<Library>(json.text);
                foreach (Reaction r in Enum.GetValues(typeof(Reaction)))
                    if (data.clips[(int)r].expression!=r.ToString())
                        throw new InvalidOperationException("Unexpected reaction order");
            }
            return data.clips[(int)id];
        }

        public Reaction reaction;
        public bool playing=true, loop=true;
        [Range(.1f,2)] public float speed=1;
        [Min(0)] public float seconds;
        static readonly string[] Keys={"Signature","SignatureClosed","Smirk","SmirkClosed",
            "TalkWarm","TalkWarmClosed","Fcl_EYE_Close","Fcl_MTH_A"};
        readonly int[] slots=new int[Keys.Length];
        readonly float[] saved=new float[Keys.Length];
        Transform head,left,right;
        Quaternion h0,l0,r0;
        SkinnedMeshRenderer face;

        void Bind()
        {
            var animator=GetComponent<Animator>();
            if (!animator.isHuman) throw new InvalidOperationException("Expected a humanoid Headset avatar");
            head=animator.GetBoneTransform(HumanBodyBones.Head);
            left=animator.GetBoneTransform(HumanBodyBones.LeftEye);
            right=animator.GetBoneTransform(HumanBodyBones.RightEye);
            if (!head || !left || !right) throw new InvalidOperationException("Missing head or eyes");
            foreach (var r in GetComponentsInChildren<SkinnedMeshRenderer>(true))
            {
                if (!r.sharedMesh || r.sharedMesh.GetBlendShapeIndex("SignatureClosed")<0) continue;
                for (int i=0;i<Keys.Length;i++)
                {
                    int ix=r.sharedMesh.GetBlendShapeIndex(Keys[i]);
                    if (ix<0) throw new InvalidOperationException("Missing "+Keys[i]);
                    slots[i]=ix;
                    saved[i]=r.GetBlendShapeWeight(ix);
                }
                h0=head.localRotation;
                l0=left.localRotation;
                r0=right.localRotation;
                face=r;
                return;
            }
            throw new InvalidOperationException("Expected the Headset 23 expressions");
        }

        public void Apply(Reaction id,float time)
        {
            var f=GetClip(id).Sample(time);
            if (!face) Bind();
            // UniVRM reflects the glTF X axis. Angles are in degrees.
            head.localRotation=h0*Quaternion.Euler(f.pitch,-f.yaw,-f.roll);
            var eye=Quaternion.Euler(0,-f.gaze,0);
            left.localRotation=l0*eye;
            right.localRotation=r0*eye;
            int index=2*(int)id;
            for(int i=0;i<6;i++)
            {
                float w=i==index ? 1-f.blink : i==index+1 ? f.blink : 0;
                face.SetBlendShapeWeight(slots[i],100*f.strength*w);
            }
            face.SetBlendShapeWeight(slots[6],100*f.blink*(1-f.strength));
            face.SetBlendShapeWeight(slots[7],100*f.strength*f.speech);
        }

        public void Play(Reaction id)
        {
            reaction=id;
            seconds=0;
            playing=true;
        }

        public void Tick(float delta)
        {
            if (!float.IsFinite(delta) || delta<0) throw new ArgumentOutOfRangeException(nameof(delta));
            var clip=GetClip(reaction);
            if (playing)
            {
                seconds+=delta*speed;
                if (seconds>=clip.duration)
                {
                    if (loop) seconds%=clip.duration;
                    else { seconds=clip.duration; playing=false; }
                }
            }
            Apply(reaction,seconds);
        }

        void LateUpdate()
        {
            try { Tick(Time.deltaTime); }
            catch (Exception ex) { enabled=false; Debug.LogException(ex,this); }
        }

        void OnDisable() => Release();

        public void Release()
        {
            if (!face) return;
            if (head) head.localRotation=h0;
            if (left) left.localRotation=l0;
            if (right) right.localRotation=r0;
            for(int i=0;i<slots.Length;i++) face.SetBlendShapeWeight(slots[i],saved[i]);
            face=null;
        }
    }
}
