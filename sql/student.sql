
CREATE TABLE student(
    st_name VARCHAR(50),
    id      INTEGER PRIMARY KEY
);

INSERT INTO student VALUES (&st_name,&id);


SELECT * FROM student;