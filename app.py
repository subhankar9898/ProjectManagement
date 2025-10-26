from flask import Flask, request, jsonify
from flask_jwt_extended import JWTManager, create_access_token, jwt_required, get_jwt_identity
from flask_cors import CORS

# --- Database Configuration ---
DB_USERNAME = "root"
DB_PASSWORD = "Gudu%402005"  # Your URL-encoded password
DB_NAME = "project_management_tool"
DB_HOST = "127.0.0.1"        # Using 127.0.0.1 instead of 'localhost'

# MySQL connection string
DATABASE_URI = f"mysql+mysqlconnector://{DB_USERNAME}:{DB_PASSWORD}@{DB_HOST}/{DB_NAME}"

# --- App Initialization ---
app = Flask(__name__)

# --- App Configuration ---
# Configure the database URI
app.config["SQLALCHEMY_DATABASE_URI"] = DATABASE_URI
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False

# Configure JWT settings (we need a 'secret key' to sign the tokens)
app.config["JWT_SECRET_KEY"] = "aBcxY12!#z98pQ"  # Your secret key

# --- Extensions Initialization ---
# Initialize JWT
jwt = JWTManager(app)

# Initialize CORS (to allow your frontend to make requests)
CORS(app)

# Import and initialize the database *after* app config
from models import db, User, Project, Task
db.init_app(app) # Initialize db with the app

# --- A Simple Test Route ---
@app.route('/')
def hello():
    return "Hello, your backend is running!"

# --- User Authentication Endpoints ---

@app.route('/api/register', methods=['POST'])
def register_user():
    # Get the JSON data from the request
    data = request.get_json()

    # Extract fields
    email = data.get('email')
    full_name = data.get('full_name')
    password = data.get('password')
    role = data.get('role', 'Developer') # Default to 'Developer' if not provided

    # Basic validation
    if not email or not full_name or not password:
        return jsonify({"message": "Email, full_name, and password are required!"}), 400

    if role not in ['Admin', 'Manager', 'Developer']:
        return jsonify({"message": "Invalid role!"}), 400

    # Check if user already exists
    existing_user = User.query.filter_by(email=email).first()
    if existing_user:
        return jsonify({"message": "Email already registered!"}), 400

    # Create new user object
    new_user = User(
        full_name=full_name,
        email=email,
        role=role
    )
    # Hash the password
    new_user.set_password(password)

    # Add to database
    try:
        db.session.add(new_user)
        db.session.commit()
    except Exception as e:
        db.session.rollback()
        return jsonify({"message": f"Database error: {str(e)}"}), 500

    return jsonify({
        "message": f"User {full_name} registered successfully as a {role}!"
    }), 201

@app.route('/api/login', methods=['POST'])
def login_user():
    # Get the JSON data from the request
    data = request.get_json()
    email = data.get('email')
    password = data.get('password')

    if not email or not password:
        return jsonify({"message": "Email and password are required!"}), 400

    # Find the user by email
    user = User.query.filter_by(email=email).first()

    # Check if user exists and if the password is correct
    if user and user.check_password(password):
        # Create a new access token
        access_token = create_access_token(identity=str(user.id)) # Use str(user.id)
        return jsonify({
            "message": "Login successful!",
            "access_token": access_token,
            "user": {
                "id": user.id,
                "full_name": user.full_name,
                "email": user.email,
                "role": user.role
            }
        }), 200
    else:
        # If user doesn't exist or password incorrect
        return jsonify({"message": "Invalid email or password!"}), 401

@app.route('/api/protected', methods=['GET'])
@jwt_required()  # This decorator protects the route
def protected_route():
    # Get the user ID from the token (it's a string)
    current_user_id = get_jwt_identity()
    
    # Find the user in the database
    user = User.query.get(int(current_user_id)) # Convert ID to int

    if not user:
        return jsonify({"message": "User not found!"}), 404

    return jsonify({
        "message": f"Hello, {user.email}! You have access.",
        "user_info": {
            "id": user.id,
            "email": user.email,
            "role": user.role
        }
    }), 200

# --- Project Module Endpoints ---

@app.route('/api/projects', methods=['POST'])
@jwt_required() # Protect this route
def create_project():
    # Get the user ID from the token
    current_user_id = int(get_jwt_identity()) # We stored it as a string, so convert back to int

    # Get data from the request
    data = request.get_json()
    name = data.get('name')
    description = data.get('description')

    if not name:
        return jsonify({"message": "Project name is required!"}), 400

    # Get the user's role
    user = User.query.get(current_user_id)
    
    # Authorization: Only Admins or Managers can create projects
    if user.role not in ['Admin', 'Manager']:
        return jsonify({"message": "You are not authorized to create projects!"}), 403 # 403 Forbidden

    # Create new project
    new_project = Project(
        name=name,
        description=description,
        owner_id=current_user_id  # The creator is the owner
    )

    try:
        db.session.add(new_project)
        db.session.commit()
        
        # Also add the creator as a member of the project
        new_project.members.append(user)
        db.session.commit()
        
    except Exception as e:
        db.session.rollback()
        return jsonify({"message": f"Database error: {str(e)}"}), 500

    return jsonify({
        "message": "Project created successfully!",
        "project": {
            "id": new_project.id,
            "name": new_project.name,
            "description": new_project.description,
            "owner_id": new_project.owner_id
        }
    }), 201

@app.route('/api/projects', methods=['GET'])
@jwt_required() # Protect this route
def get_all_projects():
    # Get the user ID from the token
    current_user_id = int(get_jwt_identity())
    
    # Find the user
    user = User.query.get(current_user_id)
    
    if not user:
        return jsonify({"message": "User not found!"}), 404

    # 'user.projects' works because of the 'backref' we set up
    # in the 'project_members' relationship in models.py
    projects = user.projects 

    # Format the output
    output = []
    for project in projects:
        output.append({
            "id": project.id,
            "name": project.name,
            "description": project.description,
            "owner_id": project.owner_id
        })

    return jsonify({"projects": output}), 200

@app.route('/api/projects/<int:project_id>/members', methods=['POST'])
@jwt_required()
def add_project_member(project_id):
    current_user_id = int(get_jwt_identity())
    user = User.query.get(current_user_id)

    # Only Admins or Managers can add members
    if user.role not in ['Admin', 'Manager']:
        return jsonify({"message": "You are not authorized!"}), 403

    project = Project.query.get(project_id)
    if not project:
        return jsonify({"message": "Project not found!"}), 404
    
    data = request.get_json()
    user_id_to_add = data.get('user_id')
    
    if not user_id_to_add:
        return jsonify({"message": "User ID is required!"}), 400

    user_to_add = User.query.get(user_id_to_add)
    if not user_to_add:
        return jsonify({"message": "User not found!"}), 404
        
    if user_to_add in project.members:
        return jsonify({"message": "User is already a member!"}), 400
        
    try:
        project.members.append(user_to_add)
        db.session.commit()
        return jsonify({"message": f"User {user_to_add.full_name} added to project {project.name}."}), 200
    except Exception as e:
        db.session.rollback()
        return jsonify({"message": f"Database error: {str(e)}"}), 500

# --- Task Module Endpoints ---

@app.route('/api/projects/<int:project_id>/tasks', methods=['POST'])
@jwt_required()
def create_task(project_id):
    # Get the user ID from the token
    current_user_id = int(get_jwt_identity())
    
    # Check user's role
    user = User.query.get(current_user_id)
    if user.role not in ['Admin', 'Manager']:
        return jsonify({"message": "You are not authorized to create tasks!"}), 403

    # Check if the project exists
    project = Project.query.get(project_id)
    if not project:
        return jsonify({"message": "Project not found!"}), 404
    
    # Check if the manager is a member of it
    if user not in project.members:
         return jsonify({"message": "You are not a member of this project!"}), 403

    # Get data from the request
    data = request.get_json()
    title = data.get('title')
    description = data.get('description')
    deadline = data.get('deadline') # Expected format: "YYYY-MM-DD"
    assignee_id = data.get('assignee_id') # The ID of the developer to assign

    if not title:
        return jsonify({"message": "Task title is required!"}), 400

    # Optional: Check if the assignee is a real user
    assignee = None
    if assignee_id:
        assignee = User.query.get(assignee_id)
        if not assignee or assignee.role != 'Developer':
            return jsonify({"message": "Invalid assignee. User must be a Developer."}), 400
        # Check if assignee is a member of the project
        if assignee not in project.members:
             return jsonify({"message": "Assignee is not a member of this project!"}), 400

    # Create the new task
    new_task = Task(
        title=title,
        description=description,
        deadline=deadline,
        project_id=project.id,
        assignee_id=assignee_id
    )

    try:
        db.session.add(new_task)
        db.session.commit()
    except Exception as e:
        db.session.rollback()
        return jsonify({"message": f"Database error: {str(e)}"}), 500

    return jsonify({
        "message": "Task created successfully!",
        "task": {
            "id": new_task.id,
            "title": new_task.title,
            "status": new_task.status,
            "project_id": new_task.project_id,
            "assignee_id": new_task.assignee_id
        }
    }), 201


# --- Run the App ---
# This makes the app runnable with `python app.py`
if __name__ == '__main__':
    app.run(debug=True)