const Task = require("../models/Task");

const listTasks = async (req, res) => {
  try {
    res.json(await Task.find());
  } catch (error) {
    res.status(500).json({ message: "Could not load tasks" });
  }
};

const deleteTask = async (req, res) => {
  await Task.findByIdAndDelete(req.params.id);
  res.status(204).end();
};

module.exports = { listTasks, deleteTask };
