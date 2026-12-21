import * as T from 'three';
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';
import { VRMLoaderPlugin } from '@pixiv/three-vrm';

const renderer = new T.WebGLRenderer({ antialias: true, preserveDrawingBuffer: true });
renderer.setClearColor(0xffffff);

window.loadFace = async ({ size, focus }) => {
  const [width, height] = size;
  renderer.setSize(width, height);
  const loader = new GLTFLoader();
  loader.register(parser => new VRMLoaderPlugin(parser));
  const { userData: { vrm } } = await loader.loadAsync('avatar.vrm');
  // Initialize MToon alpha cutoffs even when the review clock is stopped.
  for (const material of vrm.materials ?? []) material.update?.(0);
  const scene = new T.Scene();
  const sun = new T.DirectionalLight(0xfff7ed, 2.1);
  sun.position.set(.45, 1, 1);
  scene.add(vrm.scene, new T.HemisphereLight(0xfff9ff, 0xced7ff, 1.8), sun);
  const target = new T.Vector3(...focus);
  let posed = false;
  window.capture = ([yaw, pitch, expression, weight, scale, cx, cy, gaze, roll, pose, anchors={}]) => {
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
      vrm.expressionManager.setValue(expression, weight);
    }
    if (vrm.lookAt) vrm.lookAt.yaw = gaze;
    vrm.humanoid.update();
    vrm.expressionManager.update();
    vrm.lookAt?.update(0);
    vrm.scene.updateMatrixWorld(true);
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
      renderer.render(scene, cam);
      const frame = renderer.domElement.toDataURL();
      count = frame === previous ? count + 1 : 1;
      if (count === 3) return frame;
      previous = frame;
    }
    throw Error('Unstable face render');
  };
  return vrm.expressionManager.expressions.length;
};
