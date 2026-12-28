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
        const string output = "CinemaBundle";
        if (File.Exists(path)) throw new IOException("Reserved shader path already exists");
        Directory.CreateDirectory(output);
        try {
            string code=File.ReadAllText(root+"VertexCinema.shader")
                .Replace("#include \"VertexCinema.cginc\"", File.ReadAllText(root+"VertexCinema.cginc"))
                .Replace("Hidden/Skylight/VertexCinema","Hidden/Skylight/VertexCinemaPreview");
            File.WriteAllText(path,code);
            AssetDatabase.ImportAsset(path,ImportAssetOptions.ForceSynchronousImport);
            var shader=AssetDatabase.LoadAssetAtPath<Shader>(path);
            if (!shader || ShaderUtil.ShaderHasError(shader)) throw new Exception("Shader compile failed");
            var build=new AssetBundleBuild { assetBundleName="vertexcinema", assetNames=new[]{path} };
            var manifest=BuildPipeline.BuildAssetBundles(output,new[]{build},
                BuildAssetBundleOptions.ChunkBasedCompression|BuildAssetBundleOptions.StrictMode,
                BuildTarget.StandaloneWindows64);
            if (!manifest) throw new Exception("Cinema bundle failed");
            Debug.Log("CINEMA_BUNDLE_SUCCESS");
        } finally { AssetDatabase.DeleteAsset(path); }
    }
}
