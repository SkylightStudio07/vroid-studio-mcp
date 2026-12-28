using System;
using System.Collections.Generic;
using System.Text.RegularExpressions;
using UnityEngine;
using UnityEngine.Rendering;

namespace Skylight.VroidRuntime
{
    [ExecuteAlways, DisallowMultipleComponent, DefaultExecutionOrder(100)]
    public sealed class VertexHybrid : MonoBehaviour
    {
        [Serializable] class Profile {
            public string name="", prefix="";
            public float repeat=1, strength=1;
        }
        [Serializable] class Table { public Profile[] profiles=Array.Empty<Profile>(); }

        public Camera viewCamera;
        public Light keyLight;
        [Range(-120,120)] public float azimuth=30;
        [Range(0,1)] public float steel=.95f, polymer=.84f, rubber=.82f, leather=.85f, twill=.84f, silk=.64f;
        [Range(0,1)] public float environment=.85f, detail=1;
        public readonly int[] slots=new int[6];

        readonly List<(Material material,int index)> passes=new();
        readonly Texture2D[] maps=new Texture2D[7];
        Profile[] profiles;
        CommandBuffer buffer;
        Camera owner;

        void Bind(Camera camera)
        {
            var shader=Resources.Load<Shader>("VertexHybrid");
            if (!shader || !shader.isSupported) throw new InvalidOperationException("Vertex Hybrid unavailable");
            profiles=JsonUtility.FromJson<Table>(Resources.Load<TextAsset>("VertexHybridProfiles").text).profiles;
            if (profiles.Length!=6) throw new InvalidOperationException("Expected six Headset profiles");
            var data=Resources.Load<TextAsset>("VertexHybridMaps").bytes;
            int offset=0;
            for(int i=0;i<maps.Length;i++) {
                bool sky=i==6;
                var t=maps[i]=new Texture2D(sky?256:128,128,TextureFormat.RGBA32,true,true) {
                    hideFlags=HideFlags.HideAndDontSave, filterMode=FilterMode.Trilinear,
                    wrapModeU=TextureWrapMode.Repeat, wrapModeV=sky?TextureWrapMode.Clamp:TextureWrapMode.Repeat
                };
                for(int mip=0;mip<(sky?t.mipmapCount:1);mip++) {
                    t.SetPixelData(data,mip,offset);
                    offset+=Math.Max(1,t.width>>mip)*Math.Max(1,t.height>>mip)*4;
                }
                t.Apply(!sky,true);
            }
            if(offset!=data.Length) throw new InvalidOperationException("Unexpected map payload");
            var rules=Array.ConvertAll(profiles,p=>new Regex(p.prefix));
            buffer=new CommandBuffer { name="Headset Hybrid" };
            foreach(var r in GetComponentsInChildren<SkinnedMeshRenderer>()) {
                if(!r.enabled || !r.sharedMesh) continue;
                var materials=r.sharedMaterials;
                for(int i=0;i<Math.Min(materials.Length,r.sharedMesh.subMeshCount);i++) {
                    var m=materials[i];
                    if(!m || m.renderQueue>2500) continue;
                    int k=Array.FindIndex(rules,rx=>rx.IsMatch(m.name));
                    if(k<0) continue;
                    var pass=new Material(shader) { hideFlags=HideFlags.HideAndDontSave };
                    passes.Add((pass,k));
                    pass.SetTexture("_Paint",m.mainTexture ? m.mainTexture : Texture2D.whiteTexture);
                    pass.SetTexture("_Studio",maps[6]);
                    pass.SetTexture("_DetailMap",maps[k]);
                    pass.SetFloat("_Repeat",profiles[k].repeat);
                    pass.SetFloat("_MaskKind",m.name.Contains("_Body_00_SKIN")?1:m.name.StartsWith("FaceBridge_23_")?2:0);
                    pass.SetFloat("_Profile",k);
                    buffer.DrawRenderer(r,pass,i,0);
                    slots[k]++;
                }
            }
            if(Array.Exists(slots,n=>n==0)) throw new InvalidOperationException("Expected Headset material groups");
            owner=camera;
            owner.AddCommandBuffer(CameraEvent.AfterForwardOpaque,buffer);
        }

        public void Apply(Camera camera)
        {
            if(!camera) throw new ArgumentNullException(nameof(camera));
            if(!isActiveAndEnabled) throw new InvalidOperationException("Enable VertexHybrid before applying");
            if(owner!=camera || buffer==null) {
                Release();
                try { Bind(camera); }
                catch { Release(); throw; }
            }
            viewCamera=camera;
            float a=azimuth*Mathf.Deg2Rad;
            var key=keyLight ? -keyLight.transform.forward : new Vector3(-Mathf.Sin(a),.61f,Mathf.Cos(a));
            var light=camera.worldToCameraMatrix.MultiplyVector(key.normalized);
            foreach(var (pass,k) in passes) {
                float power=k switch { 0=>steel,1=>polymer,2=>rubber,3=>leather,4=>twill,_=>silk };
                pass.SetFloat("_Power",Mathf.Clamp01(power)*profiles[k].strength);
                pass.SetFloat("_Environment",Mathf.Clamp01(environment));
                pass.SetFloat("_Detail",Mathf.Clamp01(detail));
                pass.SetVector("_HybridKey",light);
                pass.SetMatrix("_ToWorld",camera.cameraToWorldMatrix);
            }
        }

        void LateUpdate() { if(viewCamera) Apply(viewCamera); else if(buffer!=null) Release(); }
        void OnDisable() => Release();

        static void DisposePrivate(UnityEngine.Object value)
        {
            if(!value) return;
            if(Application.isPlaying) Destroy(value);
            else DestroyImmediate(value);
        }

        void Release()
        {
            if(owner && buffer!=null) owner.RemoveCommandBuffer(CameraEvent.AfterForwardOpaque,buffer);
            owner=null;
            buffer?.Release();
            buffer=null;
            foreach(var pass in passes) DisposePrivate(pass.material);
            passes.Clear();
            foreach(var t in maps) DisposePrivate(t);
            Array.Clear(maps,0,maps.Length);
            Array.Clear(slots,0,slots.Length);
        }
    }
}
