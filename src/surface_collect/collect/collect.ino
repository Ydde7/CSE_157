// Road-surface data collection for XIAO MG24 Sense (CSE 157, Murphy's Law)
// Streams: time_ms,ax,ay,az  (g, 4 decimals) at a steady SAMPLE_HZ.
// Open Serial Monitor at 115200 to check output, then close it and run collect.py.

#include <LSM6DS3.h>
#include <Wire.h>

#define SAMPLE_HZ 100          // change to 200 for the 200 Hz test runs
#define BAUD      115200

LSM6DS3 myIMU(I2C_MODE, 0x6A);
const unsigned long PERIOD_US = 1000000UL / SAMPLE_HZ;
unsigned long nextUs;

void setup() {
  Serial.begin(BAUD);
  while (!Serial);

  pinMode(PD5, OUTPUT);        // powers the IMU on the MG24 Sense
  digitalWrite(PD5, HIGH);
  delay(100);

  myIMU.settings.accelRange = 4;          // +/-4 g: finer resolution, road vibration stays under 2 g
  myIMU.settings.accelSampleRate = 416;   // sensor runs faster than we read it

  if (myIMU.begin() != 0) {
    while (true) { Serial.println("# IMU error"); delay(1000); }
  }
  Serial.print("# ready hz="); Serial.println(SAMPLE_HZ);
  nextUs = micros();
}

void loop() {
  if ((long)(micros() - nextUs) >= 0) {
    nextUs += PERIOD_US;
    float ax = myIMU.readFloatAccelX();
    float ay = myIMU.readFloatAccelY();
    float az = myIMU.readFloatAccelZ();
    Serial.print(millis()); Serial.print(',');
    Serial.print(ax, 4);    Serial.print(',');
    Serial.print(ay, 4);    Serial.print(',');
    Serial.println(az, 4);
  }
}
