/** orb.ts — Three.js particle orb with state-driven color & animation */

import * as THREE from "three";

export type OrbState = "idle" | "listening" | "thinking" | "speaking" | "building" | "analyzing" | "trading";

const STATE_COLORS: Record<OrbState, number[]> = {
  idle:      [0.18, 0.10, 0.92],   // deep indigo
  listening: [0.02, 0.76, 0.98],   // cyan
  thinking:  [1.00, 0.65, 0.00],   // amber
  speaking:  [0.00, 1.00, 0.53],   // green
  building:  [1.00, 0.55, 0.00],   // orange
  analyzing: [0.00, 0.80, 0.80],   // teal
  trading:   [0.10, 0.90, 0.30],   // bright green
};

export class ParticleOrb {
  private scene:    THREE.Scene;
  private camera:   THREE.PerspectiveCamera;
  private renderer: THREE.WebGLRenderer;
  private particles!: THREE.Points;
  private positions!: Float32Array;
  private velocities!: Float32Array;
  private targetColor = new THREE.Color(...STATE_COLORS.idle);
  private currentColor = new THREE.Color(...STATE_COLORS.idle);
  private state: OrbState = "idle";
  private clock = new THREE.Clock();
  private animFrame = 0;
  private N = 4000;

  constructor(private canvas: HTMLCanvasElement) {
    this.scene    = new THREE.Scene();
    this.camera   = new THREE.PerspectiveCamera(60, 1, 0.1, 100);
    this.camera.position.z = 2.8;

    this.renderer = new THREE.WebGLRenderer({ canvas, alpha: true, antialias: true });
    this.renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
    this.resize();

    this._buildParticles();
    this._animate();

    window.addEventListener("resize", () => this.resize());
  }

  private _buildParticles(): void {
    const pos  = new Float32Array(this.N * 3);
    const vel  = new Float32Array(this.N * 3);
    const size = new Float32Array(this.N);

    for (let i = 0; i < this.N; i++) {
      const theta  = Math.random() * Math.PI * 2;
      const phi    = Math.acos(2 * Math.random() - 1);
      const r      = 0.6 + Math.random() * 0.4;
      pos[i * 3]     = r * Math.sin(phi) * Math.cos(theta);
      pos[i * 3 + 1] = r * Math.sin(phi) * Math.sin(theta);
      pos[i * 3 + 2] = r * Math.cos(phi);
      vel[i * 3]     = (Math.random() - 0.5) * 0.002;
      vel[i * 3 + 1] = (Math.random() - 0.5) * 0.002;
      vel[i * 3 + 2] = (Math.random() - 0.5) * 0.002;
      size[i]        = Math.random() * 3 + 1;
    }
    this.positions  = pos;
    this.velocities = vel;

    const geo = new THREE.BufferGeometry();
    geo.setAttribute("position", new THREE.BufferAttribute(pos, 3));
    geo.setAttribute("size",     new THREE.BufferAttribute(size, 1));

    const mat = new THREE.PointsMaterial({
      size:         0.03,
      sizeAttenuation: true,
      transparent:  true,
      opacity:      0.85,
      blending:     THREE.AdditiveBlending,
      depthWrite:   false,
      color:        this.currentColor,
    });

    this.particles = new THREE.Points(geo, mat);
    this.scene.add(this.particles);
  }

  private _animate(): void {
    this.animFrame = requestAnimationFrame(() => this._animate());
    const t = this.clock.getElapsedTime();
    const pulse = this.state === "idle" ? 0 : Math.sin(t * 4) * 0.08;

    // Rotate orb
    this.particles.rotation.y = t * 0.15;
    this.particles.rotation.x = Math.sin(t * 0.3) * 0.2;

    // Breathe
    const breathe = 1 + Math.sin(t * 1.2) * 0.05 + pulse;
    this.particles.scale.setScalar(breathe);

    // Lerp color
    this.currentColor.lerp(this.targetColor, 0.04);
    (this.particles.material as THREE.PointsMaterial).color.copy(this.currentColor);

    // Swirl particles
    const pos = this.positions;
    for (let i = 0; i < this.N; i++) {
      pos[i * 3]     += this.velocities[i * 3];
      pos[i * 3 + 1] += this.velocities[i * 3 + 1];
      pos[i * 3 + 2] += this.velocities[i * 3 + 2];
      // Attract back to sphere surface
      const len = Math.sqrt(
        pos[i * 3] ** 2 + pos[i * 3 + 1] ** 2 + pos[i * 3 + 2] ** 2
      );
      const target = 0.6 + Math.sin(t + i) * 0.1;
      const diff   = (target - len) / len;
      pos[i * 3]     *= 1 + diff * 0.02;
      pos[i * 3 + 1] *= 1 + diff * 0.02;
      pos[i * 3 + 2] *= 1 + diff * 0.02;
    }
    (this.particles.geometry.attributes.position as THREE.BufferAttribute).needsUpdate = true;

    this.renderer.render(this.scene, this.camera);
  }

  setState(state: OrbState): void {
    this.state = state;
    const c = STATE_COLORS[state] ?? STATE_COLORS.idle;
    this.targetColor.setRGB(c[0], c[1], c[2]);
  }

  resize(): void {
    const w = this.canvas.clientWidth;
    const h = this.canvas.clientHeight;
    this.renderer.setSize(w, h, false);
    this.camera.aspect = w / h;
    this.camera.updateProjectionMatrix();
  }

  destroy(): void {
    cancelAnimationFrame(this.animFrame);
    this.renderer.dispose();
  }
}
