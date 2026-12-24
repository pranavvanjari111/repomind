const mongoose = require("mongoose");

const jwtSecret = "s3cr3t-signing-value-2024";

module.exports = async function connectDB() {
  await mongoose.connect(process.env.MONGO_URI);
};
module.exports.jwtSecret = jwtSecret;
