/**
 * SkillCraft AI - Interactive 3D Educational Scene using Three.js
 */

document.addEventListener('DOMContentLoaded', () => {
    const container = document.getElementById('hero-canvas-container');
    if (!container || typeof THREE === 'undefined') return;

    // Check reduced motion preference
    if (window.matchMedia('(prefers-reduced-motion: reduce)').matches) {
        return;
    }

    const scene = new THREE.Scene();
    const camera = new THREE.PerspectiveCamera(60, container.clientWidth / container.clientHeight, 0.1, 1000);
    camera.position.z = 25;

    const renderer = new THREE.WebGLRenderer({ alpha: true, antialias: true });
    renderer.setSize(container.clientWidth, container.clientHeight);
    renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
    container.appendChild(renderer.domElement);

    // Ambient & Point Lighting
    const ambientLight = new THREE.AmbientLight(0xffffff, 0.6);
    scene.add(ambientLight);

    const blueLight = new THREE.PointLight(0x3b82f6, 4, 50);
    blueLight.position.set(15, 10, 10);
    scene.add(blueLight);

    const purpleLight = new THREE.PointLight(0x8b5cf6, 4, 50);
    purpleLight.position.set(-15, -10, 10);
    scene.add(purpleLight);

    // 1. Floating Centerpiece: High-Tech Icosahedron Mesh & Wireframe
    const geoIcosa = new THREE.IcosahedronGeometry(7, 1);
    const matSolid = new THREE.MeshStandardMaterial({
        color: 0x0e1626,
        roughness: 0.2,
        metalness: 0.85,
        wireframe: false
    });
    const solidMesh = new THREE.Mesh(geoIcosa, matSolid);
    solidMesh.position.set(12, 1, -2);
    scene.add(solidMesh);

    const matWire = new THREE.MeshBasicMaterial({
        color: 0x60a5fa,
        wireframe: true,
        transparent: true,
        opacity: 0.4
    });
    const wireMesh = new THREE.Mesh(geoIcosa, matWire);
    wireMesh.scale.set(1.05, 1.05, 1.05);
    wireMesh.position.set(12, 1, -2);
    scene.add(wireMesh);

    // 2. Torus Ring Orbiting
    const geoTorus = new THREE.TorusGeometry(10, 0.15, 16, 100);
    const matTorus = new THREE.MeshBasicMaterial({
        color: 0xa855f7,
        transparent: true,
        opacity: 0.35
    });
    const torus = new THREE.Mesh(geoTorus, matTorus);
    torus.position.set(12, 1, -2);
    torus.rotation.x = Math.PI / 3;
    scene.add(torus);

    // 3. Ambient Star / Particle Constellation
    const particleCount = 180;
    const particleGeometry = new THREE.BufferGeometry();
    const positions = new Float32Array(particleCount * 3);

    for (let i = 0; i < particleCount * 3; i += 3) {
        positions[i] = (Math.random() - 0.5) * 60;
        positions[i + 1] = (Math.random() - 0.5) * 40;
        positions[i + 2] = (Math.random() - 0.5) * 30;
    }
    particleGeometry.setAttribute('position', new THREE.BufferAttribute(positions, 3));

    const particleMaterial = new THREE.PointsMaterial({
        color: 0x38bdf8,
        size: 0.25,
        transparent: true,
        opacity: 0.6
    });
    const particleSystem = new THREE.Points(particleGeometry, particleMaterial);
    scene.add(particleSystem);

    // Mouse Parallax Interaction
    let mouseX = 0;
    let mouseY = 0;
    let targetX = 0;
    let targetY = 0;

    window.addEventListener('mousemove', (e) => {
        mouseX = (e.clientX - window.innerWidth / 2) * 0.0008;
        mouseY = (e.clientY - window.innerHeight / 2) * 0.0008;
    });

    // Resize Handler
    window.addEventListener('resize', () => {
        if (!container) return;
        camera.aspect = container.clientWidth / container.clientHeight;
        camera.updateProjectionMatrix();
        renderer.setSize(container.clientWidth, container.clientHeight);
    });

    // Animation Loop
    let clock = new THREE.Clock();

    function animate() {
        requestAnimationFrame(animate);
        const delta = clock.getDelta();

        // Rotate central object
        solidMesh.rotation.x += delta * 0.2;
        solidMesh.rotation.y += delta * 0.3;
        wireMesh.rotation.x += delta * 0.2;
        wireMesh.rotation.y += delta * 0.3;

        torus.rotation.z += delta * 0.15;
        torus.rotation.y += delta * 0.1;

        // Slow particle drift
        particleSystem.rotation.y += delta * 0.04;

        // Smooth camera dampening to mouse
        targetX += (mouseX - targetX) * 0.05;
        targetY += (mouseY - targetY) * 0.05;
        camera.position.x = targetX * 10;
        camera.position.y = -targetY * 10;
        camera.lookAt(0, 0, 0);

        renderer.render(scene, camera);
    }

    animate();
});
