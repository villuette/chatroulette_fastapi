<template>
    <div class="container">
        <h2>WebRTC Chat Roulette</h2>

        <div class="status">{{ status }}</div>

        <!-- Своя камера (маленькая, muted) -->
        <video
            v-if="localStream"
            :srcObject="localStream"
            autoplay
            muted
            playsinline
            class="video local"
        ></video>

        <!-- Камера пира -->
        <video
            v-if="remoteStream"
            :srcObject="remoteStream"
            autoplay
            playsinline
            class="video remote"
        ></video>
    </div>
</template>

<script setup>
import { ref, onMounted, onUnmounted } from "vue";

// === Реактивные состояния ===
const status = ref("Подключение...");
const localStream = ref(null);
const remoteStream = ref(null);

// === Локальные переменные (не реактивные, но нужны для WebRTC) ===
let ws = null;
let pc = null;
let myUserId = null;
let peerId = null;

// === Константы ===
const SIGNALING_URL = "ws://localhost:8000/ws";
const RTC_CONFIG = {
    iceServers: [{ urls: "stun:stun.l.google.com:19302" }],
};

// === Утилита логирования ===
function log(msg) {
    console.log(`[DEBUG] ${msg}`);
    status.value = msg;
}

async function getMediaStream() {
    try {
        const constraints = {
            video: { width: 640, height: 480, facingMode: "user" },
            audio: true,
        };
        const stream = await navigator.mediaDevices.getUserMedia(constraints);
        log("🎥 Медиа получены");
        return stream;
    } catch (err) {
        log(`❌ Ошибка: ${err.message}`);
        return new MediaStream();
    }
}

// === Создание WebRTC-соединения ===
async function createPeerConnection(isInitiator) {
    log("Создаём RTCPeerConnection...");

    const mediaStream = await getMediaStream();
    pc = new RTCPeerConnection(RTC_CONFIG);

    // Добавляем все треки в соединение
    mediaStream.getTracks().forEach((track) => {
        pc.addTrack(track, mediaStream);
    });
    localStream.value = mediaStream;

    // DataChannel только если нет треков
    if (pc.getSenders().length === 0) {
        pc.createDataChannel("fallback");
    }

    // Обработка входящего медиапотока
    pc.ontrack = (event) => {
        const stream = event.streams[0];
        // ✅ ИСПРАВЛЕНО: getTracks(), а не getMediaTracks()
        stream.getTracks().forEach((track) => {
            track.enabled = true;
        });
        remoteStream.value = stream;
        log("🎥 Получен медиапоток от пира");
    };

    // Отправка ICE-кандидатов
    pc.onicecandidate = (e) => {
        if (e.candidate && ws?.readyState === WebSocket.OPEN) {
            ws.send(
                JSON.stringify({
                    to: peerId,
                    type: "candidate",
                    candidate: e.candidate,
                }),
            );
        }
    };

    // Состояние соединения
    pc.onconnectionstatechange = () => {
        const state = pc.connectionState;
        log(`📡 ICE connection state: ${state}`);
        if (state === "connected") {
            log("✅ P2P СОЕДИНЕНИЕ УСТАНОВЛЕНО!");
        }
    };

    pc.oniceconnectionstatechange = () => {
        log(`🧊 ICE state: ${pc.iceConnectionState}`);
    };

    // Offer/Answer
    if (isInitiator) {
        log("🚀 Я инициатор — создаю offer");
        pc.createOffer()
            .then((offer) => pc.setLocalDescription(offer))
            .then(() => {
                ws.send(
                    JSON.stringify({
                        to: peerId,
                        type: "offer",
                        sdp: pc.localDescription.sdp,
                    }),
                );
                log("📤 Отправляем offer через сигналинг");
            })
            .catch((err) => {
                log(`❌ Ошибка при создании offer: ${err.message}`);
            });
    } else {
        log("👂 Я отвечаю — жду offer");
    }
}

// === Подключение к сигналингу ===
function connectToSignaling() {
    log("🔌 Подключаемся к сигналинг-серверу...");
    ws = new WebSocket(SIGNALING_URL);

    ws.onopen = () => {
        ws.send(
            JSON.stringify({
                country: "RU",
                gender: "m",
                search_tags: ["vue"],
            }),
        );
        log("✅ Сигналинг: соединение установлено");
        log("📤 Отправлены метаданные");
    };

    ws.onmessage = async (event) => {
        let msg;
        try {
            msg = JSON.parse(event.data);
        } catch (e) {
            log(`❌ Невалидный JSON: ${event.data}`);
            return;
        }

        log(`📩 Получено сообщение: ${msg.type}`);

        if (msg.type === "my_id") {
            myUserId = msg.my_id;
            log(`🆔 Мой ID: ${myUserId}`);
            return;
        }

        if (msg.type === "waiting_for_peer") {
            log("⏳ Жду пару...");
            return;
        }

        if (msg.type === "match_found") {
            peerId = msg.peer;
            log(`🎯 Найден пир: ${peerId}`);
            const isInitiator = myUserId < peerId;
            await createPeerConnection(isInitiator);
            return;
        }

        if (msg.type === "offer") {
            log("📥 Получен offer");
            try {
                await pc.setRemoteDescription({ type: "offer", sdp: msg.sdp });
                log("✅ Remote description (offer) установлена");

                const answer = await pc.createAnswer();
                await pc.setLocalDescription(answer);
                log("✅ Local description (answer) установлена");

                ws.send(
                    JSON.stringify({
                        to: msg.from,
                        type: "answer",
                        sdp: answer.sdp,
                    }),
                );
                log("📤 Answer отправлен");
            } catch (err) {
                log(`❌ Ошибка при обработке offer: ${err.message}`);
            }
            return;
        }

        if (msg.type === "answer") {
            log("📥 Получен answer");
            try {
                await pc.setRemoteDescription({ type: "answer", sdp: msg.sdp });
                log("✅ Remote description (answer) установлена");
            } catch (err) {
                log(`❌ Ошибка при установке answer: ${err.message}`);
            }
            return;
        }

        if (msg.type === "candidate") {
            log("📥 Получен ICE-кандидат");
            try {
                await pc.addIceCandidate(msg.candidate);
                log("✅ ICE-кандидат принят");
            } catch (err) {
                log(`⚠️ Ошибка кандидата: ${err.message}`);
            }
            return;
        }
    };

    ws.onerror = (err) => {
        log(`❌ Сигналинг ошибка: ${err.message}`);
    };

    ws.onclose = () => {
        log("🔌 Сигналинг закрыт");
    };
}

// === Жизненный цикл ===
onMounted(() => {
    connectToSignaling();
});

onUnmounted(() => {
    if (ws) ws.close();
    if (pc) pc.close();
    // Освобождаем локальный поток
    if (localStream.value) {
        localStream.value.getTracks().forEach((track) => track.stop());
    }
});
</script>

<style scoped>
.container {
    text-align: center;
    padding: 20px;
    font-family:
        -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
    position: relative;
}
.status {
    margin: 20px 0;
    padding: 12px;
    background: #f0f9ff;
    border: 1px solid #bee6fd;
    border-radius: 6px;
    font-weight: 500;
}
.video {
    width: 400px;
    margin: 10px;
    border: 1px solid #ddd;
    border-radius: 8px;
    background: #000;
}
.local {
    width: 160px;
    opacity: 0.8;
    position: absolute;
    top: 20px;
    right: 20px;
    border: 2px solid white;
}
</style>
