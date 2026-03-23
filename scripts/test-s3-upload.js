require('dotenv').config({ path: './backend/.env' });
const { uploadBase64Image } = require('../backend/utils/s3Service');

// Minimal base64 JPEG (1x1 pixel)
const sampleBase64 = "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8/5+hHgAHggJ/PchI7wAAAABJRU5ErkJggg==";

async function testUpload() {
    console.log("Starting S3 upload test...");
    console.log("Using bucket:", process.env.S3_BUCKET_NAME);

    try {
        const url = await uploadBase64Image(sampleBase64, "tests");
        console.log("SUCCESS! Image uploaded to:", url);
    } catch (error) {
        console.error("FAILED! Error during upload:", error.message);
        process.exit(1);
    }
}

testUpload();
