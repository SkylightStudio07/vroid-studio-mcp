import * as T from 'three';
import { exerciseHair } from './hair-motion.js';
import { bindViewFit } from './view-fit.mjs';
import { pose as setPose } from './lift-pose.mjs';
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';
import { VRMLoaderPlugin } from '@pixiv/three-vrm';

const renderer = new T.WebGLRenderer({ antialias: true, preserveDrawingBuffer: true });
renderer.setClearColor(0xffffff);

window.loadFace = async ({ size, focus, omitForTest=[], viewFit=false }) => {
  const [width, height] = size;
  renderer.setSize(width, height);
  const loader = new GLTFLoader();
  loader.register(parser => new VRMLoaderPlugin(parser));
  const { userData: { vrm } } = await loader.loadAsync('avatar.vrm');
  window.exerciseHair = () => exerciseHair(vrm);
  const correctives=viewFit?bindViewFit(vrm):null;
  // Initialize MToon alpha cutoffs even when the review clock is stopped.
  for (const material of vrm.materials ?? []) material.update?.(0);
  const scene = new T.Scene();
  if (omitForTest.length) {
    const hidden = new Set();
    vrm.scene.traverse(obj => {
      if (!obj.isMesh) return;
      for (const m of [obj.material].flat()) {
        const name = m.name.replace(/ \(Outline\)$/, '');
        if (omitForTest.includes(name)) {
          m.visible = false;
          hidden.add(name);
        }
      }
    });
    if (hidden.size !== omitForTest.length) throw Error('Unknown or repeated test omission');
  }
  const sun = new T.DirectionalLight(0xfff7ed, 2.1);
  sun.position.set(.45, 1, 1);
  scene.add(vrm.scene, new T.HemisphereLight(0xfff9ff, 0xced7ff, 1.8), sun);
  const target = new T.Vector3(...focus);
  let active = renderer;
  // Final pass only. Keep skinning, morphs, depth, cutouts and outline extrusion.
  window.startLabels = () => {
    const labels = [];
    const seen = new Set();
    active = new T.WebGLRenderer({antialias:false, preserveDrawingBuffer:true});
    active.setSize(width,height);
    active.setClearColor(0);
    scene.traverse(obj => {
      if (!obj.isMesh) return;
      for (const material of [obj.material].flat()) {
        if (seen.has(material)) continue;
        seen.add(material);
        const label = material.name.replace(/ \(Outline\)$/, '');
        if (!labels.includes(label)) labels.push(label);
        const id = labels.indexOf(label)+1;
        if (!label || id>254) throw Error('Label pass needs 1..254 named materials');
        const compile = material.onBeforeCompile.bind(material);
        material.onBeforeCompile = (shader, context) => {
          compile(shader, context);
          shader.fragmentShader = shader.fragmentShader.replace(/void\s+main\s*\(/,'void shadeOriginal(') +
            '\nvoid main(){shadeOriginal(); gl_FragColor=vec4('+id+'.0/255.0,1.0,0.0,1.0);}';
        };
        material.customProgramCacheKey = () => 'label-'+material.uuid;
        material.blending = T.NoBlending;
        material.needsUpdate = true;
      }
    });
    return labels;
  };
  window.isolateCheek = () => {
    renderer.setClearColor(0x1c2331);
    let found = false;
    vrm.scene.traverse(obj => {
      if (!obj.isMesh) return;
      const flat = m => {
        const face = m.name.includes('_Face_00_SKIN') && !m.name.includes('Outline');
        found ||= face;
        return new T.MeshBasicMaterial({color:0xffeadc,visible:face});
      };
      obj.material = Array.isArray(obj.material) ? obj.material.map(flat) : flat(obj.material);
    });
    if (!found) throw Error('Missing Headset face material');
  };
  let posed = false;
  window.capture = ([yaw, pitch, expression, weight, scale, cx, cy, gaze, roll, pose, anchors={}, eyePitch=0, key=[.45,1,1], close=0, speech=0]) => {
    if (!Array.isArray(key) || key.length!==3 || !key.every(Number.isFinite) ||
        Math.hypot(...key)<1e-6) throw Error('Invalid key light direction');
    sun.position.set(...key);
    if (pose || posed) {
      vrm.humanoid.resetNormalizedPose();
      if (pose && typeof pose === 'object' && !Array.isArray(pose)) {
        for (const [name,rotation] of Object.entries(pose)) {
          const bone = vrm.humanoid.getNormalizedBoneNode(name);
          if (!bone || !Array.isArray(rotation) || rotation.length !== 4 ||
              !rotation.every(Number.isFinite) || Math.abs(Math.hypot(...rotation)-1) > .0001)
            throw Error('Invalid normalized pose for '+name);
          bone.quaternion.fromArray(rotation);
        }
      } else if (pose === 'relaxed') {
        for (const [side,sign] of [['left',1],['right',-1]]) {
          const upper = vrm.humanoid.getNormalizedBoneNode(side+'UpperArm');
          const lower = vrm.humanoid.getNormalizedBoneNode(side+'LowerArm');
          upper.rotation.z = -sign*1.18;
          lower.rotation.y = -sign*.47;
        }
      } else if (pose) throw Error('Unknown review pose');
      posed = !!pose;
    }
    const cam = new T.OrthographicCamera(-cx/scale, (width-cx)/scale, cy/scale, (cy-height)/scale, .01, 10);
    cam.position.setFromSphericalCoords(2, (90-pitch)*Math.PI/180, yaw*Math.PI/180).add(target);
    cam.lookAt(target);
    cam.rotateZ(-roll*Math.PI/180);
    vrm.expressionManager.resetValues();
    if (expression) {
      if (!vrm.expressionManager.getExpression(expression)) throw Error('Unknown expression ' + expression);
      if(close || speech) setPose(vrm.expressionManager,expression,weight,close,speech);
      else vrm.expressionManager.setValue(expression, weight);
    }
    if (vrm.lookAt) {
      vrm.lookAt.yaw = gaze;
      vrm.lookAt.pitch = -eyePitch;
      const lid = eyePitch > 0 ? 'lidUp' : 'lidDown';
      if (eyePitch && vrm.expressionManager.getExpression(lid)) {
        const closed = /^(blink(Left|Right)?|happy|Laugh|WinkLeft|WinkRight)$/.test(expression) ? weight : 0;
        vrm.expressionManager.setValue(lid, Math.min(1,Math.abs(eyePitch)/90)*(1-closed));
      }
    }
    vrm.humanoid.update();
    vrm.expressionManager.update();
    vrm.lookAt?.update(0);
    vrm.scene.updateMatrixWorld(true);
    correctives?.update(cam);
    if (posed && typeof pose === 'object') {
      cam.updateMatrixWorld();
      window.projectedBones = {};
      for (const name of Object.keys(vrm.humanoid.humanBones)) {
        const p = vrm.humanoid.getNormalizedBoneNode(name).getWorldPosition(new T.Vector3()).project(cam);
        window.projectedBones[name] = [(p.x+1)*width/2,(1-p.y)*height/2];
      }
      for (const [key,[name,offset]] of Object.entries(anchors)) {
        const bone=vrm.humanoid.getNormalizedBoneNode(name);
        const p=bone.localToWorld(new T.Vector3(...offset)).project(cam);
        window.projectedBones[key]=[(p.x+1)*width/2,(1-p.y)*height/2];
      }
    }
    let previous, count = 0;
    for (let i = 0; i < 30; i++) {
      active.render(scene, cam);
      const frame = active.domElement.toDataURL();
      count = frame === previous ? count + 1 : 1;
      if (count === 3) return frame;
      previous = frame;
    }
    throw Error('Unstable face render');
  };
  return vrm.expressionManager.expressions.length;
};
