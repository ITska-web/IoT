#include <Arduino.h>
#include <WiFi.h>
#include <esp_now.h>
#include <esp_wifi.h>
#include <OneWire.h>
#include <DallasTemperature.h>
#include "config.h"

// =============================================================================
// ServerGuard IoT — Rack Node Firmware (ESP32-C3 SuperMini)
// =============================================================================

// Telemetry packet structure sent over ESP-NOW
typedef struct __attribute__((packed)) {
    float temp_in;
    float temp_out;
    bool  online;
    char  node_mac[18];
} RackNodeData;

// OneWire and DallasTemperature instances
static OneWire oneWire(PIN_DS18B20);
static DallasTemperature dsSensors(&oneWire);

// Sensor ROM addresses
static DeviceAddress sensorInAddress;
static DeviceAddress sensorOutAddress;
static bool hasSensorIn = false;
static bool hasSensorOut = false;

// Peer configuration for Main Gateway
static esp_now_peer_info_t gatewayPeer;
static const uint8_t gatewayMac[6] = GATEWAY_MAC;
static uint8_t currentChannel = 1;
static char nodeMacAddress[18] = {0};

// Delivery status tracking from ESP-NOW send callback
static volatile bool sendCompleted = false;
static volatile bool sendDelivered = false;

// Loop timing
static unsigned long lastSendTime = 0;

// =============================================================================
// ESP-NOW Send Callback
// =============================================================================
void onDataSent(const uint8_t *mac_addr, esp_now_send_status_t status) {
    sendCompleted = true;
    sendDelivered = (status == ESP_NOW_SEND_SUCCESS);
}

// =============================================================================
// Helper Functions
// =============================================================================

// Toggle built-in LED
void toggleLed() {
    digitalWrite(PIN_LED, !digitalRead(PIN_LED));
}

// Print 8-byte 1-Wire device address to Serial
void printDeviceAddress(const DeviceAddress deviceAddress) {
    for (uint8_t i = 0; i < 8; i++) {
        if (deviceAddress[i] < 16) Serial.print('0');
        Serial.print(deviceAddress[i], HEX);
        if (i < 7) Serial.print(':');
    }
}

// Initialize OneWire bus and discover sensors by index
void initSensors() {
    Serial.println(F("[DS18B20] Initializing OneWire bus on GPIO2..."));
    dsSensors.begin();
    
    int deviceCount = dsSensors.getDeviceCount();
    Serial.printf("[DS18B20] Discovered %d sensor(s) on OneWire bus\n", deviceCount);
    
    // Discover sensor 0 (temp_in - air intake / server front)
    if (deviceCount > 0 && dsSensors.getAddress(sensorInAddress, 0)) {
        hasSensorIn = true;
        Serial.print(F("[DS18B20] Sensor 0 (temp_in) ROM Address: "));
        printDeviceAddress(sensorInAddress);
        Serial.println();
        dsSensors.setResolution(sensorInAddress, 11); // 11-bit: 0.125°C step, ~375ms conversion
    } else {
        hasSensorIn = false;
        Serial.println(F("[DS18B20] WARNING: Sensor 0 (temp_in) NOT detected!"));
    }
    
    // Discover sensor 1 (temp_out - exhaust / server rear fan)
    if (deviceCount > 1 && dsSensors.getAddress(sensorOutAddress, 1)) {
        hasSensorOut = true;
        Serial.print(F("[DS18B20] Sensor 1 (temp_out) ROM Address: "));
        printDeviceAddress(sensorOutAddress);
        Serial.println();
        dsSensors.setResolution(sensorOutAddress, 11);
    } else {
        hasSensorOut = false;
        Serial.println(F("[DS18B20] WARNING: Sensor 1 (temp_out) NOT detected!"));
    }
}

// Read temperatures from DS18B20 sensors (returns -127.0 on error/disconnection)
void readTemperatures(float &temp_in, float &temp_out) {
    dsSensors.requestTemperatures();
    
    if (hasSensorIn) {
        temp_in = dsSensors.getTempC(sensorInAddress);
    } else {
        temp_in = dsSensors.getTempCByIndex(0);
    }
    
    if (hasSensorOut) {
        temp_out = dsSensors.getTempC(sensorOutAddress);
    } else {
        temp_out = dsSensors.getTempCByIndex(1);
    }
    
    // Validate readings; -127.0f (DEVICE_DISCONNECTED_C) indicates read failure
    if (isnan(temp_in) || temp_in <= DEVICE_DISCONNECTED_C) {
        temp_in = -127.0f;
    }
    if (isnan(temp_out) || temp_out <= DEVICE_DISCONNECTED_C) {
        temp_out = -127.0f;
    }
}

// Single ESP-NOW send attempt with wait for MAC ACK
bool sendEspNowPacket(const RackNodeData &data) {
    sendCompleted = false;
    sendDelivered = false;
    
    esp_err_t err = esp_now_send(gatewayPeer.peer_addr, (const uint8_t *)&data, sizeof(data));
    if (err != ESP_OK) {
        Serial.printf("[ESP-NOW] esp_now_send error: 0x%X\n", err);
        return false;
    }
    
    // Wait for delivery status callback from Wi-Fi MAC layer
    unsigned long waitStart = millis();
    while (!sendCompleted && (millis() - waitStart < 120)) {
        delay(2);
    }
    
    if (!sendCompleted) {
        Serial.println(F("[ESP-NOW] Callback timeout (no ACK/NACK received from MAC layer)"));
        return false;
    }
    
    return sendDelivered;
}

// Scan channels 1-13 to find which Wi-Fi channel the Main Gateway is operating on
bool scanGatewayChannel() {
    Serial.println(F("[ESP-NOW] Scanning channels 1 to 13 to locate Main Gateway..."));
    
    float t_in = -127.0f;
    float t_out = -127.0f;
    readTemperatures(t_in, t_out);
    
    RackNodeData probePacket;
    probePacket.temp_in = t_in;
    probePacket.temp_out = t_out;
    probePacket.online = true;
    strncpy(probePacket.node_mac, nodeMacAddress, sizeof(probePacket.node_mac) - 1);
    probePacket.node_mac[sizeof(probePacket.node_mac) - 1] = '\0';
    
    for (uint8_t ch = 1; ch <= 13; ch++) {
        esp_wifi_set_channel(ch, WIFI_SECOND_CHAN_NONE);
        gatewayPeer.channel = ch;
        esp_now_mod_peer(&gatewayPeer);
        
        Serial.printf("[ESP-NOW] Probing channel %2u... ", ch);
        
        if (sendEspNowPacket(probePacket)) {
            currentChannel = ch;
            Serial.printf("FOUND! Gateway acknowledged on channel %u\n", ch);
            toggleLed();
            return true;
        } else {
            Serial.println(F("no response"));
        }
    }
    
    Serial.println(F("[ESP-NOW] Gateway not detected on channels 1-13. Defaulting to channel 1."));
    currentChannel = 1;
    esp_wifi_set_channel(currentChannel, WIFI_SECOND_CHAN_NONE);
    gatewayPeer.channel = currentChannel;
    esp_now_mod_peer(&gatewayPeer);
    return false;
}

// Send telemetry data to gateway with one retry on failure
bool sendTelemetryWithRetry(const RackNodeData &data) {
    Serial.printf("[ESP-NOW] [CH %u] Sending: temp_in=%.2f C, temp_out=%.2f C, online=%s, mac=%s\n",
                  currentChannel, data.temp_in, data.temp_out, data.online ? "true" : "false", data.node_mac);
    
    // Attempt 1
    if (sendEspNowPacket(data)) {
        Serial.println(F("[ESP-NOW] Delivery SUCCESS (ACK received)"));
        toggleLed();
        return true;
    }
    
    // On failure: retry once
    Serial.println(F("[ESP-NOW] [WARN] Attempt 1 failed. Retrying (attempt 2)..."));
    delay(50);
    
    if (sendEspNowPacket(data)) {
        Serial.println(F("[ESP-NOW] Delivery SUCCESS on retry (ACK received)"));
        toggleLed();
        return true;
    }
    
    // Both attempts failed: continue and attempt channel scan to find moved gateway
    Serial.println(F("[ESP-NOW] [FAIL] Retry failed. Gateway unreachable on current channel."));
    scanGatewayChannel();
    return false;
}

// =============================================================================
// Setup
// =============================================================================
void setup() {
    // 1. Initialize Serial at 115200 baud
    Serial.begin(115200);
    delay(1000); // Allow USB-CDC / UART on ESP32-C3 to stabilize
    Serial.println();
    Serial.println(F("=================================================="));
    Serial.println(F("   ServerGuard IoT — Rack Node Firmware (ESP32-C3) "));
    Serial.println(F("=================================================="));
    
    // 2. Initialize built-in LED
    pinMode(PIN_LED, OUTPUT);
    digitalWrite(PIN_LED, HIGH);
    
    // 3. Initialize WiFi in STA mode (no connection, just for ESP-NOW)
    WiFi.mode(WIFI_STA);
    WiFi.disconnect();
    
    uint8_t baseMac[6];
    WiFi.macAddress(baseMac);
    snprintf(nodeMacAddress, sizeof(nodeMacAddress), "%02X:%02X:%02X:%02X:%02X:%02X",
             baseMac[0], baseMac[1], baseMac[2], baseMac[3], baseMac[4], baseMac[5]);
    Serial.printf("[WIFI] Station Mode initialized. Device MAC: %s\n", nodeMacAddress);
    
    // 4. Initialize ESP-NOW
    if (esp_now_init() != ESP_OK) {
        Serial.println(F("[ESP-NOW] CRITICAL ERROR: esp_now_init() failed! Restarting in 3s..."));
        delay(3000);
        ESP.restart();
    }
    Serial.println(F("[ESP-NOW] Initialized successfully."));
    
    // Register send status callback
    esp_now_register_send_cb(onDataSent);
    
    // Register Main Gateway as peer
    memset(&gatewayPeer, 0, sizeof(gatewayPeer));
    memcpy(gatewayPeer.peer_addr, gatewayMac, 6);
    gatewayPeer.channel = currentChannel;
    gatewayPeer.encrypt = false;
    
    Serial.printf("[ESP-NOW] Adding gateway peer: %02X:%02X:%02X:%02X:%02X:%02X on ch %u\n",
                  gatewayMac[0], gatewayMac[1], gatewayMac[2],
                  gatewayMac[3], gatewayMac[4], gatewayMac[5], currentChannel);
    
    esp_err_t peerStatus = esp_now_add_peer(&gatewayPeer);
    if (peerStatus != ESP_OK) {
        Serial.printf("[ESP-NOW] ERROR: Failed to add gateway peer (0x%X)\n", peerStatus);
    } else {
        Serial.println(F("[ESP-NOW] Gateway peer added successfully."));
    }
    
    // 5. Initialize OneWire and discover DS18B20 sensors
    initSensors();
    
    // 6. Scan channels 1-13 to find the gateway's operating channel
    scanGatewayChannel();
    
    Serial.println(F("[SYSTEM] Initialization complete. Starting periodic transmission."));
    Serial.printf("[SYSTEM] ESP-NOW send interval: %d ms\n", ESPNOW_SEND_INTERVAL_MS);
}

// =============================================================================
// Main Loop
// =============================================================================
void loop() {
    unsigned long currentMillis = millis();
    
    if (currentMillis - lastSendTime >= ESPNOW_SEND_INTERVAL_MS) {
        lastSendTime = currentMillis;
        
        // 1. Read temperature sensors
        float temp_in = -127.0f;
        float temp_out = -127.0f;
        readTemperatures(temp_in, temp_out);
        
        // 2. Pack data into struct
        RackNodeData data;
        data.temp_in = temp_in;
        data.temp_out = temp_out;
        data.online = true;
        strncpy(data.node_mac, nodeMacAddress, sizeof(data.node_mac) - 1);
        data.node_mac[sizeof(data.node_mac) - 1] = '\0';
        
        // 3. Send over ESP-NOW with retry & LED toggle on success
        sendTelemetryWithRetry(data);
    }
    
    delay(10); // Short delay to prevent tight CPU looping
}
