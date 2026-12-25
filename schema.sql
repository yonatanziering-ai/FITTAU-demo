-- Fresh MySQL schema only. Run in a dedicated empty database.
CREATE TABLE trainer (
trainer_id VARCHAR(9),
first_name VARCHAR(50) NOT NULL, 
last_name VARCHAR(50) NOT NULL,
phone_num VARCHAR(10) NOT NULL,
birth_date DATE NOT NULL,
removal_date DATE,

PRIMARY KEY (trainer_id));

CREATE TABLE membership_plan (
plan_name VARCHAR(50),
duration_months INT NOT NULL,
price DECIMAL(10,2) NOT NULL,

PRIMARY KEY (plan_name));

CREATE TABLE special_type (
type_id INT AUTO_INCREMENT,
difficulty INT NOT NULL CHECK (difficulty BETWEEN 1 AND 5),
type_name VARCHAR(50) NOT NULL UNIQUE,
max_participants INT NOT NULL CHECK (max_participants BETWEEN 1 AND 20),
price DECIMAL(10,2) NOT NULL,

PRIMARY KEY (type_id));

CREATE TABLE fixed_slot (
slot_id INT AUTO_INCREMENT,
slot_type ENUM('regular', 'special') NOT NULL,
day_of_week ENUM('Sunday', 'Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday') NOT NULL,
start_time TIME NOT NULL,

PRIMARY KEY (slot_id),
UNIQUE (day_of_week, start_time));

CREATE TABLE app_user (
user_id VARCHAR(9),
first_name VARCHAR(50) NOT NULL,
last_name VARCHAR(50) NOT NULL,
phone_num VARCHAR(10) NOT NULL,
birth_date DATE NOT NULL,
email VARCHAR(100) NOT NULL UNIQUE,
password_hash VARCHAR(255) NOT NULL,

PRIMARY KEY (user_id));

CREATE TABLE trainee (
trainee_id VARCHAR(9),
registration_date DATE NOT NULL,
city VARCHAR(50) NOT NULL,
street VARCHAR(50) NOT NULL,
house_num VARCHAR(10) NOT NULL,
is_approved ENUM('yes', 'no') NOT NULL DEFAULT 'no',
signed_health ENUM('yes', 'no') NOT NULL DEFAULT 'no',

PRIMARY KEY (trainee_id),
FOREIGN KEY (trainee_id) REFERENCES app_user(user_id));

CREATE TABLE manager (
manager_id VARCHAR(9),

PRIMARY KEY (manager_id),
FOREIGN KEY (manager_id) REFERENCES app_user(user_id));

CREATE TABLE purchase (
purchase_id INT AUTO_INCREMENT,
plan_name VARCHAR(50) NOT NULL,
trainee_id VARCHAR(9) NOT NULL,
start_date DATE NOT NULL,
purchase_datetime DATETIME NOT NULL,
amount_paid DECIMAL(10,2) NOT NULL,

PRIMARY KEY (purchase_id),
FOREIGN KEY (plan_name) REFERENCES membership_plan(plan_name),
FOREIGN KEY (trainee_id) REFERENCES trainee(trainee_id));

CREATE TABLE training (
training_id INT AUTO_INCREMENT,
trainer_id VARCHAR(9) NOT NULL,
manager_id VARCHAR(9) NOT NULL,
slot_id INT NOT NULL,
training_date DATE NOT NULL,

PRIMARY KEY (training_id),
UNIQUE (slot_id, training_date),
FOREIGN KEY (trainer_id) REFERENCES trainer(trainer_id),
FOREIGN KEY (manager_id) REFERENCES manager(manager_id),
FOREIGN KEY (slot_id) REFERENCES fixed_slot(slot_id));

CREATE TABLE regular_training (
training_id INT,

PRIMARY KEY (training_id),
FOREIGN KEY (training_id) REFERENCES training(training_id));

CREATE TABLE special_training (
training_id INT,
type_id INT NOT NULL,

PRIMARY KEY (training_id),
FOREIGN KEY (training_id) REFERENCES training(training_id),
FOREIGN KEY (type_id) REFERENCES special_type(type_id));

CREATE TABLE certification (
trainer_id VARCHAR(9),
type_id INT,

PRIMARY KEY (trainer_id, type_id),
FOREIGN KEY (trainer_id) REFERENCES trainer(trainer_id),
FOREIGN KEY (type_id) REFERENCES special_type(type_id));

CREATE TABLE registration (
trainee_id VARCHAR(9),
training_id INT,
registration_datetime DATETIME NOT NULL,
reg_status ENUM('active', 'cancelled') NOT NULL DEFAULT 'active',
amount_paid DECIMAL(10,2),

PRIMARY KEY (trainee_id, training_id),
FOREIGN KEY (trainee_id) REFERENCES trainee(trainee_id),
FOREIGN KEY (training_id) REFERENCES training(training_id));
