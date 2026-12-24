const User = require("../models/User");

const login = async (req, res) => {
    const user = await User.findOne({
        email: req.body.email
    });

    res.json(user);
};

module.exports = { login };
