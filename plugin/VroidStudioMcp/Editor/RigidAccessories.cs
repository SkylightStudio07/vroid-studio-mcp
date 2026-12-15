using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using UnityEngine;

namespace VroidStudioMcp;

internal static class RigidAccessories
{
    static Material Opaque(Shader shader,FaceBridgeRuntime.Addition part,Texture2D texture)
    {
        var m=new Material(shader){name=part.name,mainTexture=texture,renderQueue=2000};
        if(part.shade_rgb is { } shade)
        {
            m.SetColor("_Color",Color.white);m.SetColor("_ShadeColor",new Color(shade[0],shade[1],shade[2]));
            m.SetTexture("_ShadeTexture",texture);m.SetColor("_EmissionColor",Color.black);
            m.SetFloat("_ShadeShift",-.12f);m.SetFloat("_ShadeToony",.68f);
        }
        else
        {
            m.SetColor("_Color",Color.black);m.SetColor("_ShadeColor",Color.black);
            m.SetColor("_EmissionColor",Color.white);m.SetTexture("_EmissionMap",texture);
            m.EnableKeyword("_EMISSION");
        }
        m.SetFloat("_CullMode",2);m.SetFloat("_BlendMode",0);m.SetFloat("_ZWrite",1);
        m.SetFloat("_SrcBlend",1);m.SetFloat("_DstBlend",0);
        m.SetFloat("_OutlineWidth",part.outline_width_m*100);
        if(part.outline_width_m>0)
        {
            var c=part.outline_rgb;
            m.SetColor("_OutlineColor",new Color(c[0],c[1],c[2],1));
            m.SetFloat("_OutlineCullMode",1);m.SetFloat("_OutlineWidthMode",1);
            m.SetFloat("_OutlineColorMode",0);m.SetFloat("_OutlineLightingMix",0);
            m.EnableKeyword("MTOON_OUTLINE_COLOR_FIXED");m.EnableKeyword("MTOON_OUTLINE_WIDTH_WORLD");
        }
        return m;
    }

    // The digest fixes the order of distinct bones in the original additions. Never rebase on
    // the previous rebuild, which would accumulate error and lose the fit across save/open.
    static Dictionary<string,Matrix4x4> Bind(string hash,Transform[] bones)
    {
        var digest=Convert.FromHexString(hash);
        var data=FaceBridge.Binding;
        if(data==null)
        {
            using var stream=new MemoryStream();
            using var writer=new BinaryWriter(stream);
            writer.Write(digest);
            foreach(var bone in bones)
            {
                var source=bone.localToWorldMatrix;
                for(int i=0;i<16;i++)writer.Write(source[i]);
            }
            data=stream.ToArray();
            FaceBridge.RememberBinding(data);
        }
        using var reader=new BinaryReader(new MemoryStream(data));
        if(data.Length!=digest.Length+64*bones.Length||!reader.ReadBytes(digest.Length).SequenceEqual(digest))
            throw new ArgumentException("FACE_RIG_MISMATCH: accessory binding does not match the embedded package");
        var maps=new Dictionary<string,Matrix4x4>();
        foreach(var bone in bones)
        {
            var source=Matrix4x4.zero;
            var current=bone.localToWorldMatrix;
            bool same=true;
            for(int i=0;i<16;i++)
            {
                source[i]=reader.ReadSingle();
                same&=source[i]==current[i];
                if(!float.IsFinite(source[i]))throw new ArgumentException("FACE_RIG_MISMATCH: invalid accessory matrix");
            }
            if(Math.Abs(source.determinant)<1e-8f)
                throw new ArgumentException("FACE_RIG_MISMATCH: singular accessory matrix");
            maps.Add(bone.name,same?Matrix4x4.identity:current*source.inverse);
        }
        return maps;
    }

    internal static Matrix4x4 Matrix(float[][] rows)
    {
        var matrix=Matrix4x4.zero;
        for(int i=0;i<4;i++)for(int j=0;j<4;j++)matrix[i,j]=rows[i][j];
        return matrix;
    }

    internal static SkinnedMeshRenderer Create(SkinnedMeshRenderer face,FaceBridgeRuntime.Addition[] parts,
        Func<string,Texture2D> decode,List<UnityEngine.Object> owned,string hash,
        Dictionary<string,float[][]> sourceToBind,out Dictionary<string,Matrix4x4> maps)
    {
        var rig=face.transform.root.GetComponentsInChildren<Transform>(true);
        var names=parts.Select(p=>p.bone_name).Distinct().ToList();
        // Only anchors define the serialized rest-space mapping. Skin joints animate from that bind pose.
        maps=Bind(hash,names.Select(name=>rig.First(t=>t.name==name)).ToArray());
        // Preserve earlier accessory coordinates when extending a package after body edits.
        if(sourceToBind!=null)
            foreach(var (name,rows) in sourceToBind)maps[name]=maps[name]*Matrix(rows);
        names=names.Concat(parts.SelectMany(p=>p.skin?.bones??Array.Empty<string>())).Distinct().ToList();
        var bones=names.Select(name=>rig.First(t=>t.name==name)).ToArray();
        var shader=face.sharedMaterials.First(m=>m!=null&&m.shader.name=="VRM/MToon").shader;
        var inverse=face.transform.worldToLocalMatrix;
        var vertices=new List<Vector3>();var uv=new List<Vector2>();var weights=new List<BoneWeight>();
        var materials=new List<Material>();var triangles=new List<int[]>();
        foreach(var part in parts)
        {
            var mat=Opaque(shader,part,decode(part.rgba_png));owned.Add(mat);materials.Add(mat);
            int bone=names.IndexOf(part.bone_name),offset=vertices.Count;
            var toMesh=inverse*maps[part.bone_name];
            triangles.Add(part.triangles.Select(i=>offset+i).ToArray());
            var indices=part.skin?.bones.Select(name=>names.IndexOf(name)).ToArray();
            for(int i=0;i<part.base_world.Length;i++)
            {
                var v=part.base_world[i];
                vertices.Add(toMesh.MultiplyPoint3x4(new Vector3(v[0],v[1],v[2])));
                if(part.skin is { } skin)
                {
                    var j=skin.joints[i];var w=skin.weights[i];
                    weights.Add(new BoneWeight{boneIndex0=indices[j[0]],boneIndex1=indices[j[1]],
                        boneIndex2=indices[j[2]],boneIndex3=indices[j[3]],weight0=w[0],weight1=w[1],weight2=w[2],weight3=w[3]});
                }
                else weights.Add(new BoneWeight{boneIndex0=bone,weight0=1});
            }
            foreach(var pair in part.uv)uv.Add(new Vector2(pair[0],pair[1]));
        }
        var mesh=new Mesh{name="MCPFaceBridge.Details"};owned.Add(mesh);
        if(vertices.Count>=65535)mesh.indexFormat=UnityEngine.Rendering.IndexFormat.UInt32;
        mesh.vertices=vertices.ToArray();mesh.uv=uv.ToArray();mesh.boneWeights=weights.ToArray();
        mesh.bindposes=bones.Select(b=>b.worldToLocalMatrix*face.transform.localToWorldMatrix).ToArray();
        mesh.subMeshCount=parts.Length;
        for(int i=0;i<parts.Length;i++)mesh.SetTriangles(triangles[i],i);
        mesh.RecalculateNormals();mesh.RecalculateBounds();
        var go=new GameObject(mesh.name);owned.Add(go);go.layer=face.gameObject.layer;
        go.transform.SetParent(face.transform,false);
        var renderer=go.AddComponent<SkinnedMeshRenderer>();
        renderer.bones=bones;renderer.rootBone=face.rootBone;renderer.sharedMesh=mesh;
        renderer.sharedMaterials=materials.ToArray();renderer.updateWhenOffscreen=true;
        return renderer;
    }
}
