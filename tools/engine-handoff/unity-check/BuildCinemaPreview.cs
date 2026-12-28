using System;
using System.IO;
using UnityEditor;
using UnityEngine;

public static class BuildCinemaPreview
{
    public static void Run()
    {
        const string root = "Packages/com.skylight.vroid-runtime/Runtime/Resources/";
        const string path = "Assets/VertexCinemaPreview.shader";
        const string toon = "Assets/VertexToonPreview.shader";
        const string output = "CinemaBundle";
        if (File.Exists(path) || File.Exists(toon) || File.Exists(path+".meta") || File.Exists(toon+".meta"))
            throw new IOException("Reserved shader path already exists");
        Directory.CreateDirectory(output);
        try {
            string code=File.ReadAllText(root+"VertexCinema.shader")
                .Replace("#include \"VertexCinema.cginc\"", File.ReadAllText(root+"VertexCinema.cginc"))
                .Replace("Hidden/Skylight/VertexCinema","Hidden/Skylight/VertexCinemaPreview");
            File.WriteAllText(path,code);
            AssetDatabase.ImportAsset(path,ImportAssetOptions.ForceSynchronousImport);
            var shader=AssetDatabase.LoadAssetAtPath<Shader>(path);
            if (!shader || ShaderUtil.ShaderHasError(shader)) throw new Exception("Shader compile failed");
            File.WriteAllText(toon,File.ReadAllText(root+"VertexToon.shader")
                .Replace("#include \"VertexToon.cginc\"", File.ReadAllText(root+"VertexToon.cginc"))
                .Replace("Hidden/Skylight/VertexToon","Hidden/Skylight/VertexToonPreview"));
            AssetDatabase.ImportAsset(toon,ImportAssetOptions.ForceSynchronousImport);
            shader=AssetDatabase.LoadAssetAtPath<Shader>(toon);
            if (!shader || ShaderUtil.ShaderHasError(shader)) throw new Exception("Toon shader compile failed");
            var build=new AssetBundleBuild { assetBundleName="vertexcinema", assetNames=new[]{path,toon} };
            var manifest=BuildPipeline.BuildAssetBundles(output,new[]{build},
                BuildAssetBundleOptions.ChunkBasedCompression|BuildAssetBundleOptions.StrictMode,
                BuildTarget.StandaloneWindows64);
            if (!manifest) throw new Exception("Cinema bundle failed");
            Debug.Log("CINEMA_BUNDLE_SUCCESS");
        } finally { AssetDatabase.DeleteAsset(path); AssetDatabase.DeleteAsset(toon); }
    }
}
