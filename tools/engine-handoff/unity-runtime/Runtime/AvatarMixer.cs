using System;
using System.Collections.Generic;
using UniVRM10;
using UnityEngine;

namespace Skylight.VroidRuntime
{
    [DefaultExecutionOrder(-100), DisallowMultipleComponent, RequireComponent(typeof(Vrm10Instance))]
    public sealed class AvatarMixer : MonoBehaviour
    {
        [Serializable]
        public struct Channel
        {
            public string name;
            [Range(0, 1)] public float weight;
        }

        public Channel[] emotions = Array.Empty<Channel>();
        [Range(0, 1)] public float aa, ih, ou, ee, oh, blink;
        public bool driveGaze;
        [Range(-60, 60)] public float yaw;
        [Range(-45, 45)] public float pitch;

        Vrm10Instance vrm;
        Vrm10RuntimeExpression expression;
        readonly Dictionary<string, ExpressionKey> names = new(StringComparer.Ordinal);
        readonly Dictionary<ExpressionKey, float> saved = new();
        readonly Dictionary<ExpressionKey, float> requested = new();
        readonly List<ExpressionKey> removed = new();
        VRM10ObjectLookAt.LookAtTargetTypes previousType;
        LookAtInput previousInput;
        bool ownsGaze;

        void Update() => Apply();
        void OnDisable() => Release();

        static float Weight(float value) => float.IsFinite(value) ? Mathf.Clamp01(value) : 0;

        void Set(ExpressionKey key, float value)
        {
            if (!names.ContainsKey(key.Name)) return;
            requested[key] = value;
        }

        public void Apply()
        {
            if (!vrm) vrm = GetComponent<Vrm10Instance>();
            if (expression == null)
            {
                expression = vrm.Runtime.Expression;
                foreach (var key in expression.ExpressionKeys)
                    names[key.Name] = key;
            }
            requested.Clear();
            float total = 0;
            foreach (var channel in emotions)
            {
                if (string.IsNullOrEmpty(channel.name) || !names.TryGetValue(channel.name, out var key)
                    || key.IsProcedual) continue;
                requested.TryGetValue(key, out float value);
                float amount = Weight(channel.weight);
                requested[key] = value + amount;
                total += amount;
            }
            float vowels = Mathf.Max(1, Weight(aa)+Weight(ih)+Weight(ou)+Weight(ee)+Weight(oh));
            Set(ExpressionKey.Aa, Weight(aa)/vowels);
            Set(ExpressionKey.Ih, Weight(ih)/vowels);
            Set(ExpressionKey.Ou, Weight(ou)/vowels);
            Set(ExpressionKey.Ee, Weight(ee)/vowels);
            Set(ExpressionKey.Oh, Weight(oh)/vowels);
            Set(ExpressionKey.Blink, Weight(blink));
            removed.Clear();
            foreach (var pair in saved)
                if (!requested.ContainsKey(pair.Key))
                {
                    expression.SetWeight(pair.Key, pair.Value);
                    removed.Add(pair.Key);
                }
            foreach (var key in removed) saved.Remove(key);
            foreach (var pair in requested)
            {
                if (!saved.ContainsKey(pair.Key)) saved.Add(pair.Key, expression.GetWeight(pair.Key));
                expression.SetWeight(pair.Key, pair.Value / (pair.Key.IsProcedual ? 1 : Mathf.Max(1, total)));
            }
            if (driveGaze)
            {
                if (!ownsGaze)
                {
                    previousType = vrm.LookAtTargetType;
                    previousInput = vrm.Runtime.LookAt.LookAtInput;
                    if (!previousInput.YawPitch.HasValue && !previousInput.WorldPosition.HasValue)
                        previousInput.YawPitch = vrm.Runtime.LookAt.EyeDirection;
                    ownsGaze = true;
                }
                vrm.LookAtTargetType = VRM10ObjectLookAt.LookAtTargetTypes.YawPitchValue;
                vrm.Runtime.LookAt.SetYawPitchManually(float.IsFinite(yaw) ? Mathf.Clamp(yaw,-60,60) : 0,
                    float.IsFinite(pitch) ? Mathf.Clamp(pitch,-45,45) : 0);
            }
            else RestoreGaze();
        }

        void RestoreGaze()
        {
            if (!ownsGaze) return;
            if (vrm)
            {
                vrm.LookAtTargetType = previousType;
                vrm.Runtime.LookAt.LookAtInput = previousInput;
            }
            ownsGaze = false;
        }

        public void Release()
        {
            if (vrm && expression != null) expression.SetWeightsNonAlloc(saved);
            RestoreGaze();
            names.Clear();
            saved.Clear();
            expression = null;
        }
    }
}
