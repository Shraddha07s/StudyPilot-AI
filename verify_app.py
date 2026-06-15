# StudyPilot AI v2 Validation Suite
import werkzeug
werkzeug.__version__ = "3.1.3"
import os
import unittest
import json
import sqlite3
from app import app
from database import DB_PATH, get_db_connection, init_db

class TestStudyPilotV2(unittest.TestCase):
    
    def setUp(self):
        # Configure app for testing
        app.config['TESTING'] = True
        app.config['PROPAGATE_EXCEPTIONS'] = True
        app.config['WTF_CSRF_ENABLED'] = False
        app.config['SECRET_KEY'] = 'test_secret_key'
        self.client = app.test_client()
        
        # Clean database tables for testing
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("PRAGMA foreign_keys = OFF;")
        for table in ['users', 'subjects', 'tasks', 'study_sessions', 'notes', 'resources', 'achievements', 'daily_stats']:
            cursor.execute(f"DELETE FROM {table};")
        cursor.execute("PRAGMA foreign_keys = ON;")
        conn.commit()
        conn.close()

    def test_pages_load(self):
        # Test guest access
        response = self.client.get('/')
        self.assertEqual(response.status_code, 200)
        self.assertIn(b'Welcome to StudyPilot AI v2', response.data)
        
        # Test protected redirect
        response = self.client.get('/dashboard')
        self.assertEqual(response.status_code, 302) # Redirects to login

    def test_user_authentication_flow(self):
        # 1. Register User
        reg_data = {
            'name': 'Test Student',
            'email': 'student@studypilot.ai',
            'password': 'password123',
            'confirm_password': 'password123'
        }
        response = self.client.post('/register', data=reg_data, follow_redirects=True)
        self.assertEqual(response.status_code, 200)
        self.assertIn(b'Registration successful', response.data)

        # 2. Login User
        login_data = {
            'email': 'student@studypilot.ai',
            'password': 'password123'
        }
        response = self.client.post('/login', data=login_data, follow_redirects=True)
        self.assertEqual(response.status_code, 200)
        self.assertIn(b'Welcome back', response.data)
        
        # Test dashboard works after login
        response = self.client.get('/dashboard')
        self.assertEqual(response.status_code, 200)
        self.assertIn(b'Test Student', response.data)

    def test_full_application_lifecycle(self):
        # Register and Login
        self.client.post('/register', data={
            'name': 'Active Learner',
            'email': 'active@studypilot.ai',
            'password': 'pass',
            'confirm_password': 'pass'
        })
        self.client.post('/login', data={
            'email': 'active@studypilot.ai',
            'password': 'pass'
        })

        # 1. Add a Subject
        sub_data = {
            'name': 'Data Structures',
            'priority': 'H',
            'difficulty': 'Hard',
            'estimated_hours': '15',
            'exam_date': '2026-07-01'
        }
        response = self.client.post('/subjects/add', data=sub_data, follow_redirects=True)
        self.assertEqual(response.status_code, 200)
        self.assertIn(b'Subject added successfully', response.data)

        # Retrieve Subject ID
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT id FROM subjects WHERE name = 'Data Structures'")
        subject = cursor.fetchone()
        self.assertIsNotNone(subject)
        sub_id = subject['id']
        conn.close()

        # 2. Add Tasks
        task_data = {
            'subject_id': str(sub_id),
            'topic': 'Linked Lists',
            'title': 'Implement Doubly Linked List',
            'due_date': '2026-06-25'
        }
        response = self.client.post('/tasks/add', data=task_data, follow_redirects=True)
        self.assertEqual(response.status_code, 200)
        self.assertIn(b'Task added successfully', response.data)

        # Add a second task to keep subject active (In Progress)
        task_data2 = {
            'subject_id': str(sub_id),
            'topic': 'Stacks',
            'title': 'Implement Stack operations',
            'due_date': '2026-06-26'
        }
        response2 = self.client.post('/tasks/add', data=task_data2, follow_redirects=True)
        self.assertEqual(response2.status_code, 200)
        self.assertIn(b'Task added successfully', response2.data)

        # Retrieve Task ID
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT id FROM tasks WHERE subject_id = ?", (sub_id,))
        task = cursor.fetchone()
        self.assertIsNotNone(task)
        task_id = task['id']
        conn.close()

        # 3. Toggle Task Status via AJAX
        response = self.client.post(f'/tasks/toggle/{task_id}')
        if response.status_code != 200:
            print("TOGGLE TASK ERROR:", response.status_code, response.data)
        self.assertEqual(response.status_code, 200)
        data = json.loads(response.data)
        self.assertTrue(data['success'])
        self.assertTrue(data['is_completed'])

        # 4. Save Notes & Resource
        response = self.client.post('/notes/add', data={
            'subject_id': str(sub_id),
            'title': 'Linked List Notes',
            'content': 'A doubly linked list has previous and next pointers...'
        }, follow_redirects=True)
        self.assertEqual(response.status_code, 200)
        self.assertIn(b'Note saved successfully', response.data)

        # 5. Start and End a Study Session Tracker
        response = self.client.post('/tracker/start', data={'subject_id': str(sub_id)})
        self.assertEqual(response.status_code, 200)
        data = json.loads(response.data)
        self.assertTrue(data['success'])

        response = self.client.post('/tracker/end', data={'notes': 'Reviewed pointer operations'})
        self.assertEqual(response.status_code, 200)
        data = json.loads(response.data)
        self.assertTrue(data['success'])
        self.assertIn('streak_current', data)

        # 6. Test AI Chat Assistant Coach
        response = self.client.post('/ai/chat', 
                                   data=json.dumps({'message': 'what should i study today?'}),
                                   content_type='application/json')
        self.assertEqual(response.status_code, 200)
        data = json.loads(response.data)
        self.assertIn('reply', data)
        self.assertIn('Data Structures', data['reply'])

        # 7. Test Export CSV and PDF
        response = self.client.get('/export/csv')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.content_type, 'text/csv')

        response = self.client.get('/export/pdf')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.content_type, 'application/pdf')

if __name__ == '__main__':
    unittest.main()
