(() => {
    const csrfToken = document.querySelector('meta[name="csrf-token"]')?.content ?? '';
    const camera = document.getElementById('camera-video');
    let stream = null;

    document.querySelectorAll('[data-open-dialog]').forEach((button) => {
        button.addEventListener('click', () => document.getElementById(button.dataset.openDialog)?.showModal());
    });
    document.querySelectorAll('[data-close-dialog]').forEach((button) => {
        button.addEventListener('click', () => button.closest('dialog')?.close());
    });
    document.querySelectorAll('form[data-confirm]').forEach((form) => {
        form.addEventListener('submit', (event) => {
            if (!window.confirm(form.dataset.confirm)) event.preventDefault();
        });
    });

    const tabs = document.querySelectorAll('.action-tab');
    tabs.forEach((tab) => tab.addEventListener('click', () => {
        tabs.forEach((item) => {
            const selected = item === tab;
            item.classList.toggle('is-selected', selected);
            item.setAttribute('aria-selected', String(selected));
        });
        document.querySelectorAll('.action-panel').forEach((panel) => {
            panel.classList.toggle('is-hidden', panel.id !== tab.dataset.panel);
        });
    }));

    const startButton = document.getElementById('camera-start');
    const stopButton = document.getElementById('camera-stop');
    const runCheckButton = document.getElementById('run-check');
    const runEnrollButton = document.getElementById('run-enroll');
    const consent = document.getElementById('enroll-consent');
    const personSelect = document.getElementById('enroll-person');
    const stage = document.getElementById('camera-stage');
    const cameraStatus = document.getElementById('camera-status');

    function updateEnrollmentButton() {
        runEnrollButton.disabled = !stream || !personSelect.value || !consent.checked;
    }

    if (startButton) {
        startButton.addEventListener('click', async () => {
            if (!navigator.mediaDevices?.getUserMedia) {
                showResult('auth-result', 'Camera access requires localhost or HTTPS in a supported browser.', 'failed');
                return;
            }
            try {
                stream = await navigator.mediaDevices.getUserMedia({
                    audio: false,
                    video: { width: { ideal: 640 }, height: { ideal: 480 }, facingMode: 'user' },
                });
                camera.srcObject = stream;
                await camera.play();
                stage.classList.add('is-live');
                cameraStatus.classList.add('is-on');
                cameraStatus.innerHTML = '<i></i> Camera active';
                startButton.disabled = true;
                stopButton.disabled = false;
                runCheckButton.disabled = false;
                updateEnrollmentButton();
            } catch (error) {
                showResult('auth-result', error.name === 'NotAllowedError'
                    ? 'Camera permission was denied. Allow camera access and try again.'
                    : 'Could not start the camera. Check that it is connected and available.', 'failed');
            }
        });

        stopButton.addEventListener('click', stopCamera);
        runCheckButton.addEventListener('click', async () => {
            await postCapture('/api/authenticate', 'auth-result');
        });
        runEnrollButton.addEventListener('click', async () => {
            const employeeId = personSelect.value;
            if (!employeeId) return;
            const result = await postCapture(`/api/enroll/${encodeURIComponent(employeeId)}`, 'enroll-result', { consent: consent.checked });
            if (result?.ok) window.setTimeout(() => window.location.reload(), 900);
        });
        consent.addEventListener('change', updateEnrollmentButton);
        personSelect.addEventListener('change', updateEnrollmentButton);
        window.addEventListener('pagehide', stopCamera);
    }

    function stopCamera() {
        if (stream) stream.getTracks().forEach((track) => track.stop());
        stream = null;
        if (!camera) return;
        camera.srcObject = null;
        stage.classList.remove('is-live');
        cameraStatus.classList.remove('is-on');
        cameraStatus.innerHTML = '<i></i> Camera off';
        startButton.disabled = false;
        stopButton.disabled = true;
        runCheckButton.disabled = true;
        updateEnrollmentButton();
    }

    async function postCapture(path, resultId, extra = {}) {
        if (!stream || !camera.videoWidth) {
            showResult(resultId, 'Start the camera and wait for the preview before capturing.', 'failed');
            return null;
        }
        const canvas = document.createElement('canvas');
        const maxWidth = 640;
        const scale = Math.min(1, maxWidth / camera.videoWidth);
        canvas.width = Math.round(camera.videoWidth * scale);
        canvas.height = Math.round(camera.videoHeight * scale);
        canvas.getContext('2d').drawImage(camera, 0, 0, canvas.width, canvas.height);
        const imageData = canvas.toDataURL('image/jpeg', 0.82);
        canvas.width = 0;
        canvas.height = 0;
        showResult(resultId, 'Processing the image in memory…', 'pending');
        try {
            const response = await fetch(path, {
                method: 'POST',
                headers: { 'Content-Type': 'application/json', 'X-CSRFToken': csrfToken },
                body: JSON.stringify({ ...extra, image_data: imageData }),
            });
            const data = await response.json();
            if (!response.ok) throw new Error(data.error || 'The request could not be completed.');
            if (resultId === 'auth-result') {
                const person = data.employee ? ` · ${data.employee.name} (${data.employee.role})` : '';
                const detail = data.match_distance == null ? '' : ` · distance ${data.match_distance}`;
                const isMatch = data.result === 'MATCH';
                showResult(resultId, `${isMatch ? 'Match found' : 'No match'}${person}${detail} · ${data.processing_time_ms} ms`, isMatch ? 'success' : 'failed');
            } else {
                showResult(resultId, data.message, 'success');
            }
            return { ok: true, data };
        } catch (error) {
            showResult(resultId, error.message || 'Network error. Please try again.', 'failed');
            return { ok: false };
        }
    }

    function showResult(id, message, state) {
        const box = document.getElementById(id);
        if (!box) return;
        box.classList.toggle('is-success', state === 'success');
        box.classList.toggle('is-failed', state === 'failed');
        const symbol = state === 'success' ? '✓' : state === 'failed' ? '!' : '◎';
        const heading = state === 'pending' ? 'Working…' : state === 'success' ? 'Complete' : state === 'failed' ? 'Could not complete' : 'Ready';
        box.replaceChildren();
        const icon = document.createElement('span');
        icon.className = 'result-symbol';
        icon.textContent = symbol;
        const content = document.createElement('div');
        const title = document.createElement('strong');
        title.textContent = heading;
        const detail = document.createElement('small');
        detail.textContent = message;
        content.append(title, detail);
        box.append(icon, content);
    }
})();
