const router = require("express").Router();
const { listTasks, deleteTask } = require("../controllers/taskController");

router.get("/", listTasks);
router.delete("/:id", deleteTask);

module.exports = router;
